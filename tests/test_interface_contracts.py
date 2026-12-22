"""Runs every contract against the in-memory fakes (S1-00 AC01).

When a real implementation lands, add a subclass here (or in its own test module) that overrides
make(). The same tests then prove the real implementation honors the frozen interface.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from uuid import UUID

import pytest

from core.interfaces import (
    AuditSink,
    DirectoryProvider,
    PolicyEngine,
    SecretProvider,
    TicketingAdapter,
    TicketRepository,
    VerificationRepository,
)
from core.models import DecisionKind, DirectoryIdentity
from core.secret_file import FileSecretProvider
from tests.contracts.adapter_directory import DirectoryProviderContract, TicketingAdapterContract
from tests.contracts.audit_sink import AuditSinkContract
from tests.contracts.policy_secret import PolicyEngineContract, SecretProviderContract
from tests.contracts.repositories import TicketRepositoryContract, VerificationRepositoryContract
from tests.factories import make_ctx
from tests.fakes import (
    AlwaysBlockedPolicyEngine,
    FakeTicketingAdapter,
    InMemoryAuditSink,
    InMemoryDirectoryProvider,
    InMemorySecretProvider,
    InMemoryTicketRepository,
    InMemoryVerificationRepository,
    all_policy_inputs,
)


class TestInMemoryTicketRepository(TicketRepositoryContract):
    def make(self) -> TicketRepository:
        return InMemoryTicketRepository()


class TestInMemoryVerificationRepository(VerificationRepositoryContract):
    def make(self) -> VerificationRepository:
        return InMemoryVerificationRepository()


class TestInMemoryAuditSink(AuditSinkContract):
    def make(self) -> AuditSink:
        return InMemoryAuditSink()


class TestFakeTicketingAdapter(TicketingAdapterContract):
    def make(self) -> TicketingAdapter:
        return FakeTicketingAdapter()


class TestInMemoryDirectoryProvider(DirectoryProviderContract):
    def make(self, identities: Mapping[UUID, Sequence[DirectoryIdentity]]) -> DirectoryProvider:
        return InMemoryDirectoryProvider(identities)


class TestAlwaysBlockedPolicyEngine(PolicyEngineContract):
    def make(self) -> PolicyEngine:
        return AlwaysBlockedPolicyEngine()

    def test_nothing_is_ever_granted_in_sprint_1(self) -> None:
        """S1-12 AC02: every combination of inputs is blocked."""
        engine = self.make()
        ctx = make_ctx()
        inputs = all_policy_inputs()
        assert len(inputs) == 6 * 6 * 2 * 4 * 4
        for policy_input in inputs:
            decision = engine.evaluate(ctx, policy_input)
            assert decision.kind is DecisionKind.BLOCKED
            assert decision.reasons


class TestInMemorySecretProvider(SecretProviderContract):
    def make(self, secrets: Mapping[str, bytes]) -> SecretProvider:
        return InMemorySecretProvider(secrets)


class TestFileSecretProvider(SecretProviderContract):
    @pytest.fixture(autouse=True)
    def _tmp(self, tmp_path: Path) -> None:
        self.tmp = tmp_path

    def make(self, secrets: Mapping[str, bytes]) -> SecretProvider:
        for name, value in secrets.items():
            (self.tmp / name).write_bytes(value)
        return FileSecretProvider(self.tmp)

    def test_symlink_escaping_the_directory_is_rejected(self) -> None:
        outside = self.tmp.parent / "outside-secret"
        outside.write_bytes(b"top secret")
        base = self.tmp / "secrets"
        base.mkdir()
        try:
            (base / "link").symlink_to(outside)
        except OSError:
            pytest.skip("symlinks not permitted on this platform")
        from core.errors import InvalidSecretRef

        with pytest.raises(InvalidSecretRef):
            FileSecretProvider(base).get("link")

    def test_directory_is_not_a_secret(self) -> None:
        from core.errors import SecretNotFound

        (self.tmp / "adir").mkdir()
        with pytest.raises(SecretNotFound):
            FileSecretProvider(self.tmp).get("adir")
