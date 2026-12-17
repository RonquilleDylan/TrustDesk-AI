"""Builds the real FastAPI app over in-memory services, with two fictional tenants."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import timedelta
from uuid import UUID, uuid4

from fastapi.testclient import TestClient

from api.auth import AgentAuthenticator, issue_token
from api.idempotency import IdempotencyStore
from api.main import create_app
from api.services import Services
from audit.service import InMemoryHashChainAuditSink
from core.authorizations import AuthorizationService
from core.interfaces import PolicyEngine, TicketingAdapter, TicketRepository
from core.keys import InMemoryKeyValueStore
from core.models import DirectoryIdentity, WebhookCredential
from core.policy import Sprint1PolicyEngine
from core.tenancy import Role, TenantContext
from core.verifications import VerificationService
from integrations.ingestion import EventIngestionService
from integrations.mock_ticketing import MockTicketingAdapter
from integrations.webhook import WebhookAuthenticator, sign
from tests.fakes import (
    FixedClock,
    InMemoryAgentDirectory,
    InMemoryAuthMethodReader,
    InMemoryDirectoryProvider,
    InMemoryInboundEventStore,
    InMemorySecretProvider,
    InMemoryTicketRepository,
    InMemoryVerificationRepository,
)

TOKEN_KEY_REF = "agent_token_key"
TOKEN_KEY = b"test-only-agent-token-key-0123456789"
WEBHOOK_SECRET = b"test-only-webhook-secret-abcdefgh"


@dataclass
class Tenant:
    tenant_id: UUID
    agents: dict[Role, UUID]
    credential: WebhookCredential
    identities: list[DirectoryIdentity]


def _tenant(label: str) -> Tenant:
    tenant_id = uuid4()
    return Tenant(
        tenant_id=tenant_id,
        agents={role: uuid4() for role in Role if role is not Role.INTEGRATION},
        credential=WebhookCredential(
            credential_id=f"whc-{label}-generic-rest",
            integration_id=uuid4(),
            tenant_id=tenant_id,
            source_vendor="generic_rest",
            adapter="generic_rest",
            secret_ref=f"webhook_{label}",
        ),
        # Both tenants reuse the same employee and directory IDs on purpose (S1-05 AC04).
        identities=[
            DirectoryIdentity("dir-00001", "Avery Archer", "EMP-1001", False, uuid4()),
            DirectoryIdentity("dir-00002", "Blake Bennett", "EMP-1002", True, uuid4()),
            DirectoryIdentity("dir-00003", "Blake Bennett", "EMP-1003", False, uuid4()),
        ],
    )


class Harness:
    """A running app plus helpers to sign webhooks and mint agent tokens."""

    def __init__(
        self,
        *,
        tickets: TicketRepository | None = None,
        policy: PolicyEngine | None = None,
    ) -> None:
        self.clock = FixedClock()
        self.a = _tenant("a")
        self.b = _tenant("b")
        tenants = (self.a, self.b)
        self.secrets = InMemorySecretProvider(
            {
                TOKEN_KEY_REF: TOKEN_KEY,
                self.a.credential.secret_ref: WEBHOOK_SECRET,
                self.b.credential.secret_ref: b"other-tenant-secret-0987654321",
            }
        )
        self.audit = InMemoryHashChainAuditSink(self.clock)
        self.tickets = tickets or InMemoryTicketRepository()
        self.verification_repo = InMemoryVerificationRepository()
        self.inbound = InMemoryInboundEventStore()
        self.kv = InMemoryKeyValueStore()
        directory = InMemoryDirectoryProvider({t.tenant_id: t.identities for t in tenants})
        adapters: dict[str, TicketingAdapter] = {"generic_rest": MockTicketingAdapter()}
        from tests.fakes import InMemoryWebhookCredentialResolver

        webhook = WebhookAuthenticator(
            InMemoryWebhookCredentialResolver([t.credential for t in tenants]),
            self.secrets,
            self.clock,
        )
        agents = {
            (t.tenant_id, agent_id): role for t in tenants for role, agent_id in t.agents.items()
        }
        assert hasattr(self.tickets, "find_by_external_id")
        self.services = Services(
            authenticator=AgentAuthenticator(
                self.secrets, TOKEN_KEY_REF, InMemoryAgentDirectory(agents), self.clock
            ),
            idempotency=IdempotencyStore(self.kv),
            audit=self.audit,
            directory=directory,
            methods=InMemoryAuthMethodReader(),
            verifications=VerificationService(
                self.tickets,
                self.tickets,  # type: ignore[arg-type]
                self.verification_repo,
                directory,
                self.audit,
                self.clock,
            ),
            authorizations=AuthorizationService(
                self.verification_repo, policy or Sprint1PolicyEngine(), self.audit, self.clock
            ),
            ingestion=EventIngestionService(
                webhook,
                adapters,
                self.inbound,
                self.tickets,
                self.audit,
                transaction=self.inbound.transaction,
                rejection_window=self.kv,
            ),
            adapters=adapters,
            clock=self.clock,
        )
        self.client = TestClient(create_app(self.services), raise_server_exceptions=False)

    def token(self, tenant: Tenant, role: Role = Role.HELP_DESK_AGENT) -> str:
        now = int(self.clock.now().timestamp())
        return issue_token(TOKEN_KEY, tenant.tenant_id, tenant.agents[role], now, 3600)

    def headers(
        self,
        tenant: Tenant,
        role: Role = Role.HELP_DESK_AGENT,
        *,
        idempotency_key: str | None = None,
        extra: dict[str, str] | None = None,
    ) -> dict[str, str]:
        headers = {"Authorization": f"Bearer {self.token(tenant, role)}", **(extra or {})}
        if idempotency_key is not None:
            headers["Idempotency-Key"] = idempotency_key
        return headers

    def ctx(self, tenant: Tenant, correlation_id: str = "corr-harness") -> TenantContext:
        return TenantContext(
            tenant.tenant_id,
            tenant.agents[Role.HELP_DESK_AGENT],
            Role.HELP_DESK_AGENT,
            correlation_id,
        )

    def signed_post(
        self,
        payload: dict[str, object] | bytes,
        *,
        tenant: Tenant | None = None,
        secret: bytes = WEBHOOK_SECRET,
        adapter: str = "generic_rest",
        timestamp: int | None = None,
        signature: str | None = None,
        credential_id: str | None = None,
        idempotency_key: str = "idem-webhook-1",
        correlation_id: str | None = None,
    ) -> object:
        tenant = tenant or self.a
        body = payload if isinstance(payload, bytes) else json.dumps(payload).encode()
        cred = credential_id or tenant.credential.credential_id
        ts = str(timestamp if timestamp is not None else int(self.clock.now().timestamp()))
        target = f"/v1/integrations/{adapter}/events"
        sig = signature if signature is not None else sign(secret, cred, ts, "POST", target, body)
        headers = {
            "X-TrustDesk-Credential-Id": cred,
            "X-TrustDesk-Timestamp": ts,
            "X-TrustDesk-Signature": sig,
            "Idempotency-Key": idempotency_key,
            "Content-Type": "application/json",
        }
        if correlation_id:
            headers["X-Correlation-Id"] = correlation_id
        return self.client.post(target, content=body, headers=headers)

    def advance(self, seconds: int) -> None:
        self.clock.advance(timedelta(seconds=seconds))


def ticket_event(
    ticket_id: object = "T-100",
    external_event_id: str = "evt-1",
    employee: str | None = "EMP-1001",
    operation: str | None = "password_reset",
    **extra: object,
) -> dict[str, object]:
    event: dict[str, object] = {
        "external_event_id": external_event_id,
        "source_vendor": "generic_rest",
        "event_type": "ticket_created",
        "occurred_at": "2026-12-14T11:59:00+00:00",
        "ticket_id": ticket_id,
    }
    if employee:
        event["claimed_employee_id"] = employee
    if operation:
        event["requested_operation"] = operation
    event.update(extra)
    return event
