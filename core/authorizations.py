"""Authorization decisions (POST /v1/authorizations). Deny by default (product invariant 2).

The PolicyInput is built only from server-side state; nothing in the request body other than the
two identifiers is read (S1-12 AC06). In Sprint 1 there is no evidence reader, no detector and no
grant issuer, so evidence is invalid and detector states are UNAVAILABLE; a GRANTED decision from
any engine is converted to BLOCKED because no grant can be issued (S1-12 AC02).
"""

from __future__ import annotations

from contextlib import nullcontext
from uuid import UUID

from core.clock import Clock
from core.interfaces import AuditSink, PolicyEngine, VerificationRepository
from core.models import (
    DecisionKind,
    MediaState,
    PolicyDecision,
    PolicyInput,
    SocialEngineeringState,
)
from core.tenancy import TenantContext
from core.verifications import TransactionFactory, effective_status

NO_GRANT_ISSUER = "grant issuance is not implemented"


class AuthorizationService:
    """Evaluates policy for a verification session and audits every decision."""

    def __init__(
        self,
        verifications: VerificationRepository,
        policy: PolicyEngine,
        audit: AuditSink,
        clock: Clock,
        transaction: TransactionFactory = nullcontext,
    ) -> None:
        self._transaction = transaction
        self._verifications = verifications
        self._policy = policy
        self._audit = audit
        self._clock = clock

    def decide(
        self, ctx: TenantContext, verification_id: UUID, operation_id: str
    ) -> PolicyDecision:
        """Return the decision. Raises NotFound for unknown or other-tenant verifications."""
        verification = self._verifications.get(ctx, verification_id)
        policy_input = PolicyInput(
            operation=verification.operation,
            verification_status=effective_status(verification, self._clock.now()),
            evidence_valid=False,
            media=MediaState.UNAVAILABLE,
            social_engineering=SocialEngineeringState.UNAVAILABLE,
        )
        decision = self._policy.evaluate(ctx, policy_input)
        if decision.kind is DecisionKind.GRANTED:
            decision = PolicyDecision(
                DecisionKind.BLOCKED, (*decision.reasons, NO_GRANT_ISSUER), decision.policy_version
            )
        # No state changes yet; once grants are issued, the grant and this event share it.
        with self._transaction():
            self._audit.record(
                ctx,
                event_type="authorization.decided",
                outcome=decision.kind.value,
                target=f"verification:{verification_id}",
                detail={
                    "operation_id": operation_id,
                    "operation": verification.operation,
                    "policy_version": decision.policy_version,
                    "reasons": list(decision.reasons),
                    "media": policy_input.media,
                    "social_engineering": policy_input.social_engineering,
                },
            )
        return decision
