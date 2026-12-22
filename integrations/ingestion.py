"""Webhook event ingestion pipeline (S1-08).

Order of checks (each failure is final and nothing later runs):
  1. credential, timestamp freshness and HMAC over the raw bytes (WebhookAuthenticator)  -> 401
  2. the path adapter must equal the credential's bound adapter                          -> 401
  3. the body must be a JSON object                                                      -> 422
  4. the body's source_vendor must equal the credential's bound vendor                   -> 401
  5. the adapter normalizes the event; unmapped or missing fields are rejected           -> 422
  6. the event is stored once per (tenant, integration, external_event_id)    duplicate -> 200
     a duplicate must carry the same body as the first delivery (SHA-256)  different -> 409
     a duplicate whose first delivery never finished processing is processed again
  7. the ticket is created; an internal failure dead-letters the stored event            -> 202
     if even the dead-letter write fails, the request fails (500) so the sender retries
Processing first claims the stored event inside its transaction (accepted/dead_letter ->
processed), so concurrent deliveries of one event process it once, and a failed attempt never
overwrites a success.

Every outcome after the signature is verified is audited in the credential's tenant. A rejection
before that point (bad signature, stale timestamp, ...) is not authenticated, so it is logged
every time but audited at most once per credential and reason per REJECTION_AUDIT_WINDOW_SECONDS
when a window store is configured; this bounds what an unauthenticated sender can write to the
append-only chain (review FR-02). A request whose credential does not resolve has no tenant, so
it is logged without request data instead.
"""

from __future__ import annotations

import hashlib
import json
import logging
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager, nullcontext
from dataclasses import dataclass
from typing import Protocol
from uuid import UUID

from core.errors import AuthenticationFailed, Conflict, InvalidEvent
from core.interfaces import AuditSink, TicketingAdapter, TicketRepository
from core.keys import KeyValueStore, tenant_key
from core.models import EventReceipt, NormalizedEvent, ReceiptStatus, WebhookCredential
from core.redaction import redact_mapping
from core.tenancy import Role, TenantContext
from integrations.webhook import WebhookAuthenticator, WebhookRejected, WebhookRequest

logger = logging.getLogger("trustdesk.ingestion")

MAX_WEBHOOK_BODY_BYTES = 64 * 1024
REJECTION_AUDIT_WINDOW_SECONDS = 60
# Stored statuses whose processing did not complete; a duplicate delivery retries them.
_UNFINISHED_STATUSES = frozenset({"accepted", "dead_letter"})


class InboundRecordLike(Protocol):
    @property
    def receipt_id(self) -> UUID: ...

    @property
    def status(self) -> str: ...

    @property
    def duplicate(self) -> bool: ...

    @property
    def same_payload(self) -> bool: ...


class InboundEventStore(Protocol):
    def record(
        self,
        ctx: TenantContext,
        integration_id: UUID,
        event: NormalizedEvent,
        payload: Mapping[str, object],
        payload_hash: bytes,
    ) -> InboundRecordLike:
        """Insert once per (tenant, integration, external_event_id); a repeat returns the first."""
        ...

    def claim(self, ctx: TenantContext, integration_id: UUID, external_event_id: str) -> bool:
        """accepted/dead_letter -> processed; False when already processed. Use in a transaction."""
        ...

    def mark(
        self,
        ctx: TenantContext,
        integration_id: UUID,
        external_event_id: str,
        status: str,
        failure_reason: str | None = None,
    ) -> None:
        """Set dead_letter or rejected, only while the event is unfinished."""
        ...


class EventValidationFailed(InvalidEvent):
    """The signed body is malformed or cannot be normalized. Mapped to 422; message is safe."""


@dataclass(frozen=True, slots=True)
class IngestionResult:
    receipt: EventReceipt
    http_status: int


class EventIngestionService:
    """Runs the pipeline above. Adapters are looked up by the credential's bound adapter name."""

    def __init__(
        self,
        authenticator: WebhookAuthenticator,
        adapters: Mapping[str, TicketingAdapter],
        inbound: InboundEventStore,
        tickets: TicketRepository,
        audit: AuditSink,
        transaction: Callable[[], AbstractContextManager[object]] = nullcontext,
        rejection_window: KeyValueStore | None = None,
    ) -> None:
        self._transaction = transaction
        self._rejection_window = rejection_window
        self._authenticator = authenticator
        self._adapters = adapters
        self._inbound = inbound
        self._tickets = tickets
        self._audit = audit

    def ingest(
        self, path_adapter: str, request: WebhookRequest, correlation_id: str
    ) -> IngestionResult:
        """Authenticate, validate, store and process one webhook delivery."""
        try:
            credential = self._authenticator.authenticate(request)
        except WebhookRejected as rejected:
            if rejected.credential is not None:
                rejected_ctx = _integration_context(rejected.credential, correlation_id)
                logger.warning(
                    "webhook rejected reason=%s credential_id=%s correlation_id=%s",
                    rejected.reason,
                    rejected.credential.credential_id,
                    correlation_id,
                )
                if self._first_in_window(rejected_ctx, rejected.credential, rejected.reason):
                    self._reject(rejected_ctx, rejected.credential, rejected.reason)
            else:
                logger.warning(
                    "webhook rejected reason=%s correlation_id=%s", rejected.reason, correlation_id
                )
            raise
        ctx = _integration_context(credential, correlation_id)

        adapter = self._adapters.get(credential.adapter)
        if path_adapter != credential.adapter or adapter is None:
            self._reject(ctx, credential, "adapter_mismatch")
            raise AuthenticationFailed("webhook authentication failed")

        raw = _parse_object(request.body)
        if raw is None or not _storable(raw):
            self._reject(ctx, credential, "malformed_body")
            raise EventValidationFailed("request body must be a JSON object")
        claimed_vendor = raw.get("source_vendor")
        if claimed_vendor and claimed_vendor != credential.source_vendor:
            self._reject(ctx, credential, "vendor_mismatch")
            raise AuthenticationFailed("webhook authentication failed")
        try:
            event = adapter.normalize(raw)
        except InvalidEvent as exc:
            self._reject(ctx, credential, "invalid_event", detail=str(exc))
            raise EventValidationFailed(str(exc)) from None

        body_hash = hashlib.sha256(request.body).digest()
        stored = self._inbound.record(
            ctx, credential.integration_id, event, redact_mapping(raw), body_hash
        )
        if stored.duplicate and not stored.same_payload:
            self._reject(ctx, credential, "payload_mismatch")
            raise Conflict("external_event_id was already used with a different body")
        if stored.duplicate:
            self._audit.record(
                ctx,
                event_type="webhook.duplicate",
                outcome="duplicate",
                target=f"inbound_event:{stored.receipt_id}",
                detail=_event_detail(credential, event),
            )
            if stored.status in _UNFINISHED_STATUSES:
                self._process(ctx, credential, event, stored.receipt_id)
            return IngestionResult(EventReceipt(stored.receipt_id, ReceiptStatus.DUPLICATE), 200)

        return self._process(ctx, credential, event, stored.receipt_id)

    def _process(
        self,
        ctx: TenantContext,
        credential: WebhookCredential,
        event: NormalizedEvent,
        receipt_id: UUID,
    ) -> IngestionResult:
        detail = _event_detail(credential, event)
        try:
            # Claim, ticket and audit events commit together; a concurrent delivery that loses
            # the claim does nothing (its own webhook.duplicate event is already recorded).
            with self._transaction():
                if not self._inbound.claim(ctx, credential.integration_id, event.external_event_id):
                    return IngestionResult(EventReceipt(receipt_id, ReceiptStatus.DUPLICATE), 200)
                ticket = self._tickets.upsert_from_event(ctx, event) if event.ticket_id else None
                self._audit.record(
                    ctx,
                    event_type="webhook.accepted",
                    outcome="success",
                    target=f"inbound_event:{receipt_id}",
                    detail=detail,
                )
                if ticket is not None:
                    self._audit.record(
                        ctx,
                        event_type="ticket.upserted",
                        outcome="success",
                        target=f"ticket:{ticket.ticket_id}",
                        detail={"external_ticket_id": ticket.external_ticket_id},
                    )
        except Exception as exc:  # noqa: BLE001 - dead-letter any processing failure (AC06)
            reason = f"processing_failed:{type(exc).__name__}"
            logger.error(
                "webhook dead-lettered receipt_id=%s reason=%s correlation_id=%s",
                receipt_id,
                reason,
                ctx.correlation_id,
            )
            try:
                with self._transaction():
                    self._inbound.mark(
                        ctx,
                        credential.integration_id,
                        event.external_event_id,
                        "dead_letter",
                        reason,
                    )
                    self._audit.record(
                        ctx,
                        event_type="webhook.dead_lettered",
                        outcome="failure",
                        target=f"inbound_event:{receipt_id}",
                        detail={**detail, "reason": reason},
                    )
            except Exception as dead_letter_exc:  # noqa: BLE001 - logged; the sender retries
                logger.error(
                    "webhook dead-letter write failed receipt_id=%s error=%s correlation_id=%s",
                    receipt_id,
                    type(dead_letter_exc).__name__,
                    ctx.correlation_id,
                )
                # The event stays 'accepted'; a 5xx makes the sender retry, and the duplicate
                # path above processes it again.
                raise exc from None
            return IngestionResult(EventReceipt(receipt_id, ReceiptStatus.ACCEPTED), 202)

        return IngestionResult(EventReceipt(receipt_id, ReceiptStatus.ACCEPTED), 202)

    def _first_in_window(
        self, ctx: TenantContext, credential: WebhookCredential, reason: str
    ) -> bool:
        """True if this unauthenticated rejection should be audited (first in its window)."""
        if self._rejection_window is None:
            return True
        key = tenant_key(ctx, "webhook_rejection", f"{credential.credential_id}.{reason}")
        try:
            first = self._rejection_window.set(
                key, b"1", ex=REJECTION_AUDIT_WINDOW_SECONDS, nx=True
            )
        except Exception as exc:  # noqa: BLE001 - window store down: audit rather than drop
            logger.error("webhook rejection window unavailable error=%s", type(exc).__name__)
            return True
        return bool(first)

    def _reject(
        self,
        ctx: TenantContext,
        credential: WebhookCredential,
        reason: str,
        detail: str | None = None,
    ) -> None:
        payload: dict[str, object] = {"reason": reason, "credential_id": credential.credential_id}
        if detail:
            payload["detail"] = detail
        self._audit.record(
            ctx,
            event_type="webhook.rejected",
            outcome="rejected",
            target=f"integration:{credential.integration_id}",
            detail=payload,
        )


def _integration_context(credential: WebhookCredential, correlation_id: str) -> TenantContext:
    """Tenant comes from the server-side credential binding, never from the request."""
    return TenantContext(
        tenant_id=credential.tenant_id,
        agent_id=credential.integration_id,
        role=Role.INTEGRATION,
        correlation_id=correlation_id,
    )


def _parse_object(body: bytes) -> dict[str, object] | None:
    try:
        parsed = json.loads(body.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        return None
    return parsed if isinstance(parsed, dict) else None


def _storable(value: object) -> bool:
    """False if any key or string holds NUL or a lone surrogate, which PostgreSQL rejects."""
    if isinstance(value, str):
        return "\x00" not in value and not any("\ud800" <= ch <= "\udfff" for ch in value)
    if isinstance(value, dict):
        return all(_storable(k) and _storable(v) for k, v in value.items())
    if isinstance(value, list):
        return all(_storable(v) for v in value)
    return True


def _event_detail(credential: WebhookCredential, event: NormalizedEvent) -> dict[str, object]:
    return {
        "credential_id": credential.credential_id,
        "external_event_id": event.external_event_id,
        "event_type": event.event_type.value,
        "external_ticket_id": event.ticket_id,
    }
