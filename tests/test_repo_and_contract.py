"""Tests for the repository structure check, the contract drift check, and openapi.yaml itself."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import yaml

from scripts.check_contract import diff_contract, operations
from scripts.check_structure import REQUIRED_DIRS, find_problems

ROOT = Path(__file__).resolve().parent.parent


def test_repository_structure_is_complete() -> None:
    assert find_problems(ROOT) == []


def test_empty_directory_reports_every_requirement(tmp_path: Path) -> None:
    problems = find_problems(tmp_path)
    for directory in REQUIRED_DIRS:
        assert f"missing directory: {directory}/" in problems
    assert "missing ADR-0001 in docs/adr/" in problems


def test_matching_specs_have_no_drift() -> None:
    spec = {"paths": {"/v1/health": {"get": {"operationId": "getHealth"}, "parameters": []}}}
    assert diff_contract(spec, spec, strict=True) == []


def test_undocumented_route_is_drift() -> None:
    contract = {"paths": {"/v1/health": {"get": {"operationId": "getHealth"}}}}
    generated = {
        "paths": {
            "/v1/health": {"get": {"operationId": "getHealth"}},
            "/v1/secret": {"post": {"operationId": "x"}},
        }
    }
    assert diff_contract(contract, generated, strict=False) == [
        "undocumented operation implemented: POST /v1/secret"
    ]


def test_missing_route_is_drift_only_in_strict_mode() -> None:
    contract = {
        "paths": {
            "/v1/health": {"get": {"operationId": "getHealth"}},
            "/v1/users": {"get": {"operationId": "lookupUsers"}},
        }
    }
    generated = {"paths": {"/v1/health": {"get": {"operationId": "getHealth"}}}}
    assert diff_contract(contract, generated, strict=False) == []
    assert diff_contract(contract, generated, strict=True) == [
        "contract operation not implemented: GET /v1/users"
    ]


def test_operation_id_mismatch_is_drift() -> None:
    contract = {"paths": {"/v1/health": {"get": {"operationId": "getHealth"}}}}
    generated = {"paths": {"/v1/health": {"get": {"operationId": "health_v1_health_get"}}}}
    (problem,) = diff_contract(contract, generated, strict=False)
    assert "operationId differs for GET /v1/health" in problem


def test_operations_ignores_non_method_keys() -> None:
    assert operations({"paths": {"/a": {"parameters": [], "summary": "x"}}}) == {}


def _load_contract() -> dict[str, Any]:
    loaded = yaml.safe_load((ROOT / "docs" / "openapi.yaml").read_text(encoding="utf-8"))
    assert isinstance(loaded, dict)
    return loaded


def test_openapi_operation_ids_are_present_and_unique() -> None:
    ids = [op_id for op_id in operations(_load_contract()).values()]
    assert all(ids), "every operation needs an operationId"
    assert len(ids) == len(set(ids))


def test_openapi_refs_all_resolve() -> None:
    text = (ROOT / "docs" / "openapi.yaml").read_text(encoding="utf-8")
    components = _load_contract()["components"]
    for section, name in re.findall(r"#/components/(\w+)/(\w+)", text):
        assert name in components[section], f"unresolved $ref: {section}/{name}"


def test_openapi_security_schemes_used_are_defined() -> None:
    spec = _load_contract()
    defined = set(spec["components"]["securitySchemes"])
    used: set[str] = set()
    for requirement in spec.get("security", []):
        used |= set(requirement)
    for item in spec["paths"].values():
        for method, operation in item.items():
            if method in {"get", "post", "put", "delete", "patch"}:
                for requirement in operation.get("security", []):
                    used |= set(requirement)
    assert used <= defined


def test_webhook_credential_binds_tenant_vendor_and_adapter() -> None:
    spec = _load_contract()
    operation = spec["paths"]["/v1/integrations/{adapter}/events"]["post"]
    requirements = operation["security"]
    assert len(requirements) == 1
    assert set(requirements[0]) == {
        "webhookCredentialId",
        "webhookTimestamp",
        "webhookSignature",
    }

    schemes = spec["components"]["securitySchemes"]
    assert schemes["webhookCredentialId"]["name"] == "X-TrustDesk-Credential-Id"
    assert schemes["webhookTimestamp"]["name"] == "X-TrustDesk-Timestamp"
    assert schemes["webhookSignature"]["name"] == "X-TrustDesk-Signature"

    description = operation["description"].lower()
    assert "tenant_id" in description
    assert "source_vendor" in description
    assert "credential id" in description
    assert "raw request target" in description
    assert "allowed adapter" in description
    assert "must match the credential binding" in description
    assert "401" in operation["responses"]
    vendor_description = spec["components"]["schemas"]["NormalizedEvent"]["properties"][
        "source_vendor"
    ]["description"].lower()
    assert "untrusted assertion" in vendor_description
    assert "must match" in vendor_description


def test_compose_does_not_configure_a_shared_webhook_secret() -> None:
    compose = yaml.safe_load((ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
    api = compose["services"]["api"]
    assert not any(key.startswith("WEBHOOK_") for key in api.get("environment", {}))
    assert "webhook_signing_secret" not in api.get("secrets", [])
    assert "webhook_signing_secret" not in compose.get("secrets", {})
