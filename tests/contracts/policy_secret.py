"""Contract tests for PolicyEngine (S1-12) and SecretProvider (S1-08 AC07)."""

from __future__ import annotations

from collections.abc import Mapping

import pytest

from core.errors import InvalidSecretRef, SecretNotFound
from core.interfaces import PolicyEngine, SecretProvider
from core.models import (
    DecisionKind,
    MediaState,
    OperationType,
    PolicyInput,
    SocialEngineeringState,
    VerificationStatus,
)
from tests.factories import make_ctx


def _input(
    *,
    status: VerificationStatus = VerificationStatus.PENDING,
    evidence: bool = False,
    media: MediaState = MediaState.CLEAN_SIGNAL,
    social: SocialEngineeringState = SocialEngineeringState.NONE_OBSERVED,
) -> PolicyInput:
    return PolicyInput(OperationType.PASSWORD_RESET, status, evidence, media, social)


class PolicyEngineContract:
    """Properties every policy engine must keep, now and after Sprint 1."""

    def make(self) -> PolicyEngine:
        raise NotImplementedError

    def test_no_evidence_is_never_granted(self) -> None:
        decision = self.make().evaluate(make_ctx(), _input(evidence=False))
        assert decision.kind is not DecisionKind.GRANTED
        assert decision.reasons

    @pytest.mark.parametrize("media", [MediaState.UNAVAILABLE, MediaState.UNCERTAIN])
    def test_missing_or_uncertain_media_is_not_treated_as_clean(self, media: MediaState) -> None:
        decision = self.make().evaluate(
            make_ctx(),
            _input(status=VerificationStatus.VERIFIED, evidence=True, media=media),
        )
        assert decision.kind is not DecisionKind.GRANTED

    @pytest.mark.parametrize(
        "social", [SocialEngineeringState.UNAVAILABLE, SocialEngineeringState.UNCERTAIN]
    )
    def test_missing_or_uncertain_social_signal_is_not_treated_as_clean(
        self, social: SocialEngineeringState
    ) -> None:
        decision = self.make().evaluate(
            make_ctx(),
            _input(status=VerificationStatus.VERIFIED, evidence=True, social=social),
        )
        assert decision.kind is not DecisionKind.GRANTED

    def test_decision_carries_policy_version(self) -> None:
        engine = self.make()
        assert engine.evaluate(make_ctx(), _input()).policy_version == engine.version


class SecretProviderContract:
    def make(self, secrets: Mapping[str, bytes]) -> SecretProvider:
        raise NotImplementedError

    def test_returns_exact_bytes(self) -> None:
        provider = self.make({"webhook_key": b"abc\n"})
        assert provider.get("webhook_key") == b"abc\n"

    def test_missing_secret_raises(self) -> None:
        with pytest.raises(SecretNotFound):
            self.make({}).get("absent")

    @pytest.mark.parametrize(
        "ref", ["", ".", "..", "../etc/passwd", "a/b", "/etc/passwd", ".hidden"]
    )
    def test_invalid_or_traversal_refs_are_rejected(self, ref: str) -> None:
        with pytest.raises(InvalidSecretRef):
            self.make({"a": b"x"}).get(ref)
