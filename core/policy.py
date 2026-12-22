"""Sprint 1 policy engine: deterministic and deny by default (used by POST /v1/authorizations).

S1-12 owns the full rule set. Until then nothing is ever granted (S1-12 AC02), and detector
states other than clean are reported as reasons, never treated as clean (S1-12 AC04, AC05).
"""

from __future__ import annotations

from core.models import (
    DecisionKind,
    MediaState,
    PolicyDecision,
    PolicyInput,
    SocialEngineeringState,
    VerificationStatus,
)
from core.tenancy import TenantContext, require_context

SPRINT1_POLICY_VERSION = 1


class Sprint1PolicyEngine:
    """Always BLOCKED, with every reason that applies. Input must come from server-side state."""

    version = SPRINT1_POLICY_VERSION

    def evaluate(self, ctx: TenantContext, policy_input: PolicyInput) -> PolicyDecision:
        """Return a BLOCKED decision listing why. Raises MissingTenantContext without ctx."""
        require_context(ctx)
        reasons: list[str] = []
        if not policy_input.evidence_valid or (
            policy_input.verification_status is not VerificationStatus.VERIFIED
        ):
            reasons.append("no valid verified evidence")
        if policy_input.media is not MediaState.CLEAN_SIGNAL:
            reasons.append(f"media evidence is not clean ({policy_input.media.value})")
        if policy_input.social_engineering is not SocialEngineeringState.NONE_OBSERVED:
            reasons.append(
                f"social engineering signal is not clear ({policy_input.social_engineering.value})"
            )
        reasons.append("grants are disabled in Sprint 1")
        return PolicyDecision(DecisionKind.BLOCKED, tuple(reasons), self.version)
