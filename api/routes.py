"""HTTP routes for every operation in docs/openapi.yaml (S1-07 AC01, AC02).

Routes stay thin: authenticate, check the role, call a service, map the result. Endpoints whose
functionality is not built in Sprint 1 return 501 Problem responses, never a simulated success.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from datetime import datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, Header, Path, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse

from api.idempotency import Outcome, StoredResponse, fingerprint
from api.problems import CORRELATION_HEADER, correlation_id, problem
from api.schemas import (
    AuditEventOut,
    AuditPage,
    AuthMethodOut,
    AuthMethodPage,
    AuthorizationDecisionOut,
    AuthorizationRequest,
    DirectoryIdentityOut,
    DirectoryPage,
    EventReceiptOut,
    HealthOut,
    RiskState,
    SafeStr,
    VerificationCreate,
    VerificationOut,
)
from api.services import Services
from audit.service import MAX_AUDIT_PAGE, AuditQuery
from core.errors import NotFound, NotImplementedYet, PermissionDenied
from core.interfaces import MAX_DIRECTORY_RESULTS
from core.models import AuditEvent, MediaState, SocialEngineeringState, Verification
from core.tenancy import Role, TenantContext
from core.verifications import effective_status
from integrations.ingestion import MAX_WEBHOOK_BODY_BYTES
from integrations.webhook import WebhookRequest

router = APIRouter()

AGENT_ROLES = frozenset({Role.HELP_DESK_AGENT, Role.SECURITY_APPROVER, Role.TENANT_ADMIN})
AUDIT_ROLES = frozenset({Role.AUDITOR, Role.TENANT_ADMIN})
READ_ROLES = AGENT_ROLES | {Role.AUDITOR}

IdempotencyKey = Annotated[str, Header(alias="Idempotency-Key", min_length=8, max_length=128)]


def get_services(request: Request) -> Services:
    services: Services = request.app.state.services
    return services


ServicesDep = Annotated[Services, Depends(get_services)]


def current_context(request: Request, services: ServicesDep) -> TenantContext:
    """TenantContext from the bearer token only. Tenant headers, query and body are ignored."""
    return services.authenticator.authenticate(
        request.headers.get("Authorization"), correlation_id(request)
    )


ContextDep = Annotated[TenantContext, Depends(current_context)]


def require(ctx: TenantContext, roles: frozenset[Role]) -> None:
    if ctx.role not in roles:
        raise PermissionDenied("role not permitted")


def _uuid_or_not_found(value: str) -> UUID:
    """Malformed IDs get the same 404 as unknown ones, so IDs cannot be probed by format."""
    try:
        return UUID(value)
    except ValueError:
        raise NotFound("resource not found") from None


def _verification_body(verification: Verification, now: datetime) -> dict[str, Any]:
    remaining = int((verification.expires_at - now).total_seconds())
    return VerificationOut(
        verification_id=str(verification.verification_id),
        status=effective_status(verification, now).value,
        expires_in=max(0, remaining),
        available_methods=[],
        authorization="blocked",
        risk_state=RiskState(
            media=MediaState.UNAVAILABLE.value,
            social_engineering=SocialEngineeringState.UNAVAILABLE.value,
            requires_step_up=True,
        ),
    ).model_dump()


def _idempotent(
    request: Request,
    services: Services,
    ctx: TenantContext,
    operation: str,
    key: str,
    body: Mapping[str, object],
    produce: Callable[[], tuple[int, dict[str, Any]]],
) -> JSONResponse:
    reservation = services.idempotency.reserve(ctx, operation, key, fingerprint(body))
    if reservation.outcome is Outcome.REPLAY and reservation.response is not None:
        stored = reservation.response
        return JSONResponse(
            dict(stored.body),
            status_code=stored.status_code,
            headers={"Idempotent-Replayed": "true", CORRELATION_HEADER: correlation_id(request)},
        )
    try:
        status, payload = produce()
    except BaseException:
        services.idempotency.release(reservation)
        raise
    services.idempotency.complete(reservation, StoredResponse(status, payload))
    return JSONResponse(payload, status_code=status)


@router.get("/v1/health", operation_id="getHealth", tags=["health"], response_model=HealthOut)
def get_health(request: Request) -> HealthOut:
    """Liveness plus adapter mock labels. S1-14 adds database and Redis checks."""
    services: Services | None = getattr(request.app.state, "services", None)
    components: dict[str, str] = {}
    if services is not None:
        for name, adapter in services.adapters.items():
            components[f"adapter:{name}"] = "mocked" if adapter.is_mock else adapter.health().status
    return HealthOut(status="ok", components=components)


@router.post(
    "/v1/integrations/{adapter}/events",
    operation_id="ingestEvent",
    tags=["events"],
    status_code=202,
    response_model=EventReceiptOut,
)
async def ingest_event(
    request: Request,
    services: ServicesDep,
    adapter: Annotated[str, Path(max_length=64)],
    idempotency_key: IdempotencyKey,
) -> JSONResponse:
    """Signed webhook ingestion (S1-08). The HMAC covers the exact raw bytes read here."""
    body = bytearray()
    async for chunk in request.stream():
        body.extend(chunk)
        if len(body) > MAX_WEBHOOK_BODY_BYTES:
            return problem(request, 413, "too-large", "request body is too large")
    raw_path = request.scope.get("raw_path") or request.url.path.encode("utf-8")
    query = request.scope.get("query_string", b"")
    target = raw_path.decode("latin-1") + (("?" + query.decode("latin-1")) if query else "")
    webhook = WebhookRequest(
        credential_id=request.headers.get("X-TrustDesk-Credential-Id"),
        timestamp=request.headers.get("X-TrustDesk-Timestamp"),
        signature=request.headers.get("X-TrustDesk-Signature"),
        method=request.method,
        target=target,
        body=bytes(body),
    )
    result = await run_in_threadpool(
        services.ingestion.ingest, adapter, webhook, correlation_id(request)
    )
    receipt = EventReceiptOut(
        receipt_id=str(result.receipt.receipt_id), status=result.receipt.status.value
    )
    return JSONResponse(receipt.model_dump(), status_code=result.http_status)


@router.get("/v1/users", operation_id="lookupUsers", tags=["users"], response_model=DirectoryPage)
def lookup_users(
    ctx: ContextDep,
    services: ServicesDep,
    query: Annotated[SafeStr, Query(min_length=2, max_length=128)],
    limit: Annotated[int, Query(ge=1, le=MAX_DIRECTORY_RESULTS)] = 10,
) -> DirectoryPage:
    """Directory lookup resolves a claim; it is not identity proof. Minimized fields only."""
    require(ctx, AGENT_ROLES)
    matches = services.directory.search(ctx, query, limit)
    services.audit.record(
        ctx,
        event_type="directory.searched",
        outcome="success",
        detail={"result_count": len(matches), "limit": limit},
    )
    return DirectoryPage(
        items=[
            DirectoryIdentityOut(
                directory_id=m.directory_object_id,
                display_name=m.display_name,
                employee_id=m.employee_id,
                enrolled=m.enrolled,
            )
            for m in matches
        ]
    )


@router.get(
    "/v1/users/{id}/methods",
    operation_id="listMethods",
    tags=["users"],
    response_model=AuthMethodPage,
)
def list_methods(
    ctx: ContextDep,
    services: ServicesDep,
    user_id: Annotated[SafeStr, Path(alias="id", max_length=128)],
) -> AuthMethodPage:
    """Enrolled, unrevoked methods of one identity (by immutable directory ID)."""
    require(ctx, AGENT_ROLES)
    identity = services.directory.get(ctx, user_id)
    if identity.identity_id is None:
        raise NotFound("identity not found")
    methods = services.methods.list_methods(ctx, identity.identity_id)
    services.audit.record(
        ctx,
        event_type="directory.methods_listed",
        outcome="success",
        target=f"identity:{identity.directory_object_id}",
        detail={"method_count": len(methods)},
    )
    return AuthMethodPage(
        items=[
            AuthMethodOut(
                method=m.method, credential_label=m.credential_label, device_bound=m.device_bound
            )
            for m in methods
        ]
    )


@router.post(
    "/v1/verifications",
    operation_id="createVerification",
    tags=["verifications"],
    status_code=201,
    response_model=VerificationOut,
)
def create_verification(
    request: Request,
    ctx: ContextDep,
    services: ServicesDep,
    payload: VerificationCreate,
    idempotency_key: IdempotencyKey,
) -> JSONResponse:
    """Create an operation-bound verification session (idempotent on Idempotency-Key)."""
    require(ctx, AGENT_ROLES)

    def produce() -> tuple[int, dict[str, Any]]:
        created = services.verifications.create(
            ctx, payload.ticket_id, payload.employee_id, payload.operation
        )
        return 201, _verification_body(created, services.verifications.now())

    return _idempotent(
        request,
        services,
        ctx,
        "createVerification",
        idempotency_key,
        payload.model_dump(mode="json"),
        produce,
    )


@router.get(
    "/v1/verifications/{id}",
    operation_id="getVerification",
    tags=["verifications"],
    response_model=VerificationOut,
)
def get_verification(
    ctx: ContextDep,
    services: ServicesDep,
    verification_id: Annotated[str, Path(alias="id", max_length=64)],
) -> dict[str, Any]:
    """Current state. Unknown and other-tenant IDs return the same 404."""
    require(ctx, READ_ROLES)
    verification = services.verifications.get(ctx, _uuid_or_not_found(verification_id))
    return _verification_body(verification, services.verifications.now())


@router.post(
    "/v1/verifications/{id}/challenge", operation_id="createChallenge", tags=["verifications"]
)
def create_challenge(
    ctx: ContextDep, verification_id: Annotated[str, Path(alias="id", max_length=64)]
) -> None:
    """Not built in Sprint 1 (S1-07 AC02)."""
    require(ctx, AGENT_ROLES)
    raise NotImplementedYet("authentication challenges are not implemented in Sprint 1")


@router.post(
    "/v1/verifications/{id}/assertion", operation_id="submitAssertion", tags=["verifications"]
)
def submit_assertion(verification_id: Annotated[str, Path(alias="id", max_length=64)]) -> None:
    """Not built in Sprint 1 (S1-07 AC02). No verification-page token exists yet to check."""
    raise NotImplementedYet("assertion verification is not implemented in Sprint 1")


@router.post(
    "/v1/verifications/{id}/cancel",
    operation_id="cancelVerification",
    tags=["verifications"],
    response_model=VerificationOut,
)
def cancel_verification(
    ctx: ContextDep,
    services: ServicesDep,
    verification_id: Annotated[str, Path(alias="id", max_length=64)],
) -> dict[str, Any]:
    """Cancel an open session. Cancelled sessions cannot be reactivated."""
    require(ctx, AGENT_ROLES)
    cancelled = services.verifications.cancel(ctx, _uuid_or_not_found(verification_id))
    return _verification_body(cancelled, services.verifications.now())


@router.post(
    "/v1/authorizations",
    operation_id="requestAuthorization",
    tags=["authorizations"],
    response_model=AuthorizationDecisionOut,
)
def request_authorization(
    request: Request,
    ctx: ContextDep,
    services: ServicesDep,
    payload: AuthorizationRequest,
    idempotency_key: IdempotencyKey,
) -> JSONResponse:
    """Deterministic, deny-by-default decision. Never issues a grant in Sprint 1."""
    require(ctx, AGENT_ROLES)
    verification_id = _uuid_or_not_found(payload.verification_id)

    def produce() -> tuple[int, dict[str, Any]]:
        decision = services.authorizations.decide(ctx, verification_id, payload.operation_id)
        body = AuthorizationDecisionOut(
            decision=decision.kind.value,
            reasons=list(decision.reasons),
            policy_version=decision.policy_version,
        )
        return 200, body.model_dump()

    return _idempotent(
        request,
        services,
        ctx,
        "requestAuthorization",
        idempotency_key,
        payload.model_dump(mode="json"),
        produce,
    )


@router.post("/v1/operations/{id}/execute", operation_id="executeOperation", tags=["operations"])
def execute_operation(
    ctx: ContextDep, operation_id: Annotated[str, Path(alias="id", max_length=64)]
) -> None:
    """Not built in Sprint 1 (S1-07 AC02): the restricted gateway does not exist yet."""
    require(ctx, AGENT_ROLES)
    raise NotImplementedYet("operation execution is not implemented in Sprint 1")


def _audit_out(event: AuditEvent) -> AuditEventOut:
    return AuditEventOut(
        event_id=str(event.event_id),
        occurred_at=event.occurred_at.isoformat(),
        event_type=event.event_type,
        correlation_id=event.correlation_id,
        actor=event.actor,
        target=event.target,
        outcome=event.outcome,
        prev_hash=event.prev_hash,
        hash=event.hash,
    )


@router.get(
    "/v1/audit/events", operation_id="listAuditEvents", tags=["audit"], response_model=AuditPage
)
def list_audit_events(
    ctx: ContextDep,
    services: ServicesDep,
    correlation_id_filter: Annotated[
        SafeStr | None, Query(alias="correlation_id", max_length=64)
    ] = None,
    ticket_id: Annotated[UUID | None, Query()] = None,
    since: Annotated[datetime | None, Query()] = None,
    cursor: Annotated[str | None, Query(pattern=r"^[0-9]{1,18}$")] = None,
    limit: Annotated[int, Query(ge=1, le=MAX_AUDIT_PAGE)] = 50,
) -> AuditPage:
    """Scoped audit retrieval in chain order. Only the caller's tenant is ever read."""
    require(ctx, AUDIT_ROLES)
    events = services.audit.list_events(
        ctx,
        AuditQuery(
            correlation_id=correlation_id_filter,
            target=f"ticket:{ticket_id}" if ticket_id else None,
            since=since,
            after_pos=int(cursor) if cursor else 0,
            limit=limit,
        ),
    )
    last = events[-1].chain_pos if events else None
    next_cursor = str(last) if len(events) == limit and last is not None else None
    return AuditPage(items=[_audit_out(e) for e in events], next_cursor=next_cursor)
