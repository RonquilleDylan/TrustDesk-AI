"""Service wiring. The API depends only on the interfaces collected here (ARCH: ports/adapters).

build_services_from_env() wires PostgreSQL, Redis and file secrets for docker compose.
Tests build Services directly with in-memory implementations.
"""

from __future__ import annotations

import os
from collections.abc import Mapping, Sequence
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from typing import Protocol
from uuid import UUID

from sqlalchemy import Engine

from api.auth import AgentAuthenticator
from api.idempotency import IdempotencyStore
from audit.postgres import PostgresAuditSink
from audit.service import AuditReader
from core.authorizations import AuthorizationService
from core.clock import Clock, SystemClock
from core.interfaces import AuditSink, DirectoryProvider, SecretProvider, TicketingAdapter
from core.keys import KeyValueStore
from core.models import AuthMethod
from core.policy import Sprint1PolicyEngine
from core.tenancy import TenantContext
from core.verifications import VerificationService
from database.repositories import (
    PostgresAgentDirectory,
    PostgresAuthMethodReader,
    PostgresDirectoryProvider,
    PostgresInboundEventRepository,
    PostgresTicketRepository,
    PostgresVerificationRepository,
    PostgresWebhookCredentialResolver,
)
from database.transaction import transaction
from integrations.ingestion import EventIngestionService
from integrations.mock_ticketing import MockTicketingAdapter
from integrations.webhook import DEFAULT_FRESHNESS_SECONDS, WebhookAuthenticator


class AuthMethodReader(Protocol):
    def list_methods(self, ctx: TenantContext, identity_id: UUID) -> Sequence[AuthMethod]: ...


class AuditStore(AuditSink, AuditReader, Protocol):
    """An audit sink that can also be read (both production and test sinks are)."""


@dataclass(frozen=True)
class Services:
    authenticator: AgentAuthenticator
    idempotency: IdempotencyStore
    audit: AuditStore
    directory: DirectoryProvider
    methods: AuthMethodReader
    verifications: VerificationService
    authorizations: AuthorizationService
    ingestion: EventIngestionService
    adapters: Mapping[str, TicketingAdapter]
    clock: Clock = field(default_factory=SystemClock)


def build_postgres_services(
    app_engine: Engine,
    audit_engine: Engine,
    secrets: SecretProvider,
    kv_store: KeyValueStore,
    *,
    clock: Clock | None = None,
    token_key_ref: str = "agent_token_key",  # noqa: S107 - a secret_ref name, not a secret
    freshness_seconds: int = DEFAULT_FRESHNESS_SECONDS,
) -> Services:
    """Wire every service over PostgreSQL. Shared by compose start-up and integration tests."""
    clock = clock or SystemClock()

    def app_transaction() -> AbstractContextManager[object]:
        # State changes and their audit events commit together on the app login (migration 0003).
        return transaction(app_engine)

    audit = PostgresAuditSink(audit_engine, app_engine)
    tickets = PostgresTicketRepository(app_engine)
    verification_repo = PostgresVerificationRepository(app_engine)
    directory = PostgresDirectoryProvider(app_engine)
    adapters: dict[str, TicketingAdapter] = {"generic_rest": MockTicketingAdapter()}
    webhook = WebhookAuthenticator(
        PostgresWebhookCredentialResolver(app_engine), secrets, clock, freshness_seconds
    )
    return Services(
        authenticator=AgentAuthenticator(
            secrets, token_key_ref, PostgresAgentDirectory(app_engine), clock
        ),
        idempotency=IdempotencyStore(kv_store),
        audit=audit,
        directory=directory,
        methods=PostgresAuthMethodReader(app_engine),
        verifications=VerificationService(
            tickets,
            tickets,
            verification_repo,
            directory,
            audit,
            clock,
            transaction=app_transaction,
        ),
        authorizations=AuthorizationService(
            verification_repo, Sprint1PolicyEngine(), audit, clock, transaction=app_transaction
        ),
        ingestion=EventIngestionService(
            webhook,
            adapters,
            PostgresInboundEventRepository(app_engine),
            tickets,
            audit,
            transaction=app_transaction,
            rejection_window=kv_store,
        ),
        adapters=adapters,
        clock=clock,
    )


def build_services_from_env() -> Services:
    """Compose wiring from environment variables (see docker-compose.yml)."""
    import redis

    from core.secret_file import FileSecretProvider
    from database.connection import logins_from_env, make_engine

    secrets = FileSecretProvider(os.environ.get("SECRETS_DIR", "/run/secrets"))
    app_login, audit_login = logins_from_env()
    redis_client = redis.Redis(
        host=os.environ.get("REDIS_HOST", "localhost"),
        port=int(os.environ.get("REDIS_PORT", "6379")),
        password=secrets.get(os.environ.get("REDIS_PASSWORD_REF", "redis_password")).decode(),
        socket_timeout=2,
    )
    return build_postgres_services(
        make_engine(app_login, secrets),
        make_engine(audit_login, secrets),
        secrets,
        redis_client,  # type: ignore[arg-type]
        token_key_ref=os.environ.get("AGENT_TOKEN_KEY_REF", "agent_token_key"),
        freshness_seconds=int(
            os.environ.get("INGEST_FRESHNESS_SECONDS", str(DEFAULT_FRESHNESS_SECONDS))
        ),
    )
