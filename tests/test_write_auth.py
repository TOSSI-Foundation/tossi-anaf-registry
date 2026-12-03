# Copyright (c) 2026 Huawei Technologies Co., Ltd.
# All Rights Reserved.
#
# SPDX-License-Identifier: Apache-2.0

"""Bearer-token authentication for registry writes.

Writes (POST/PUT/PATCH/DELETE, except the read-only semantic query) require
"Authorization: Bearer <TOSSI_REGISTRY_TOKEN | TOSSI_AGENT_TOKEN>";
reads stay open; with no token configured nothing changes.
"""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from agent_registry import middleware as mw
from agent_registry.core import RegistryCore
from agent_registry.persistence.base import AgentRecord
from agent_registry.server import app, get_registry, get_registry_signer, get_signature_validator
from agent_registry.signature.agent_card_signature_validator import (
    AgentCardSignatureValidator, ValidationResult,
)
from a2a.types import AgentCard

CARDS = "/rest/v1/registry-center/agent-cards"
CARD = {
    "name": "tossicore-cp-agent",
    "provider": {"organization": "tossicore", "url": "https://tossicore.test"},
    "description": "TossiCore control-plane agent",
    "version": "1.0.0",
    "capabilities": {"streaming": True},
    "default_input_modes": ["application/json"],
    "default_output_modes": ["application/json"],
    "skills": [{"id": "diagnose-core", "name": "Diagnose Core", "description": "Diagnose",
                "tags": [], "input_modes": ["application/json"], "output_modes": ["application/json"]}],
}
TOKEN = "s3cret-registry-token"


def _stored_card():
    return AgentCard(name="tossicore-cp-agent", provider={"organization": "tossicore", "url": "https://tossicore.test"},
                     description="TossiCore control-plane agent", version="1.0.0",
                     capabilities={"streaming": True}, default_input_modes=[], default_output_modes=[],
                     skills=[])


@pytest.fixture
def validator():
    v = MagicMock(spec=AgentCardSignatureValidator)
    v.validate_agent_card.return_value = ValidationResult(is_valid=True)
    return v


@pytest.fixture
def client(validator):
    registry = MagicMock(spec=RegistryCore)
    registry.count.return_value = 0
    registry.get_agents.return_value = {}
    registry.get_status.return_value = "published"
    registry.get_by_key_with_owner.return_value = AgentRecord(agent_card=_stored_card(), owner=None,
                                                              status="published")
    signer = MagicMock()
    signer.is_enabled.return_value = False
    app.dependency_overrides[get_registry] = lambda: registry
    app.dependency_overrides[get_signature_validator] = lambda: validator
    app.dependency_overrides[get_registry_signer] = lambda: signer

    handler = MagicMock()
    handler.handle = AsyncMock(return_value=True)
    query_handler = MagicMock()
    query_handler.handle = AsyncMock(return_value=[_stored_card()])
    get_one_handler = MagicMock()
    get_one_handler.handle = AsyncMock(return_value=registry.get_by_key_with_owner.return_value)

    def get_handler(interface_type):
        if interface_type.value in ("query", "retrieve"):
            return query_handler
        return get_one_handler if interface_type.value == "get" else handler

    with patch("common.custom.custom_handle.HandlerRegistry.get_handler", side_effect=get_handler):
        yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def no_token(monkeypatch):
    monkeypatch.delenv("TOSSI_REGISTRY_TOKEN", raising=False)
    monkeypatch.delenv("TOSSI_AGENT_TOKEN", raising=False)


@pytest.fixture
def registry_token(monkeypatch):
    monkeypatch.setenv("TOSSI_REGISTRY_TOKEN", TOKEN)
    monkeypatch.delenv("TOSSI_AGENT_TOKEN", raising=False)


def _bearer(token=TOKEN):
    return {"Authorization": f"Bearer {token}"}


def _assert_401(resp):
    assert resp.status_code == 401
    assert resp.headers["WWW-Authenticate"].startswith("Bearer")
    assert resp.json() == {"errors": {"error": [
        {"errorMessage": "Unauthorized: a valid bearer token is required for write operations"}]}}


# ---------------------------------------------------------------- disabled --

def test_no_token_configured_keeps_writes_open(client, no_token):
    assert client.post(CARDS, json={"agentCards": [CARD]}).status_code == 201
    assert client.put(f"{CARDS}/tossicore/tossicore-cp-agent", json={"agentCards": [CARD]}).status_code == 200
    assert client.delete(f"{CARDS}/tossicore/tossicore-cp-agent").status_code == 200


# ----------------------------------------------------------------- enabled --

@pytest.mark.parametrize("headers", [{}, _bearer("wrong"), {"Authorization": TOKEN},
                                     {"Authorization": f"Basic {TOKEN}"}, {"Authorization": "Bearer "}])
def test_register_rejected_without_valid_token(client, registry_token, headers):
    _assert_401(client.post(CARDS, json={"agentCards": [CARD]}, headers=headers))


def test_register_accepted_with_token(client, registry_token):
    resp = client.post(CARDS, json={"agentCards": [CARD]}, headers=_bearer())
    assert resp.status_code == 201
    assert resp.json()["results"][0]["name"] == "tossicore-cp-agent"


def test_scheme_is_case_insensitive(client, registry_token):
    resp = client.post(CARDS, json={"agentCards": [CARD]}, headers={"Authorization": f"bearer {TOKEN}"})
    assert resp.status_code == 201


def test_update_and_delete_require_token(client, registry_token):
    url = f"{CARDS}/tossicore/tossicore-cp-agent"
    _assert_401(client.put(url, json={"agentCards": [CARD]}))
    _assert_401(client.delete(url))
    assert client.put(url, json={"agentCards": [CARD]}, headers=_bearer()).status_code == 200
    assert client.delete(url, headers=_bearer()).status_code == 200


@pytest.mark.parametrize("method,path", [
    ("post", f"{CARDS}/tossicore/tossicore-cp-agent/heartbeat"),
    ("post", "/rest/v1/registry-center/subscriptions"),
    ("delete", "/rest/v1/registry-center/subscriptions/sub-1"),
    ("post", "/rest/v1/registry-center/knowledge-graph/nodes"),
    ("put", "/rest/v1/registry-center/knowledge-graph/nodes/n1"),
    ("delete", "/rest/v1/registry-center/knowledge-graph/relationships/r1"),
    ("post", "/rest/v1/registry-center/knowledge-graph/import"),
    ("patch", f"{CARDS}/tossicore/tossicore-cp-agent"),
])
def test_every_other_mutating_route_requires_token(client, registry_token, method, path):
    _assert_401(getattr(client, method)(path, json={}) if method != "delete" else client.delete(path))


def test_reads_stay_open(client, registry_token):
    resp = client.get(CARDS)
    assert resp.status_code == 200
    assert resp.json()["agentCards"][0]["name"] == "tossicore-cp-agent"
    assert client.get(f"{CARDS}/tossicore/tossicore-cp-agent").status_code == 200


def test_semantic_query_post_is_a_read(client, registry_token):
    resp = client.post(f"{CARDS}/semantic-query", json={"task": "diagnose the core"})
    assert resp.status_code == 200


def test_fallback_to_agent_token(client, monkeypatch):
    monkeypatch.delenv("TOSSI_REGISTRY_TOKEN", raising=False)
    monkeypatch.setenv("TOSSI_AGENT_TOKEN", "agent-tok")
    _assert_401(client.post(CARDS, json={"agentCards": [CARD]}))
    assert client.post(CARDS, json={"agentCards": [CARD]}, headers=_bearer("agent-tok")).status_code == 201


def test_registry_token_takes_precedence(client, monkeypatch):
    monkeypatch.setenv("TOSSI_REGISTRY_TOKEN", TOKEN)
    monkeypatch.setenv("TOSSI_AGENT_TOKEN", "agent-tok")
    _assert_401(client.post(CARDS, json={"agentCards": [CARD]}, headers=_bearer("agent-tok")))
    assert client.post(CARDS, json={"agentCards": [CARD]}, headers=_bearer()).status_code == 201


def test_signature_validation_still_enforced_after_token(client, registry_token, validator):
    """The token gate is additive: a valid token does not bypass signature validation."""
    validator.validate_agent_card.return_value = ValidationResult(is_valid=False, error_message="bad signature")
    resp = client.post(CARDS, json={"agentCards": [CARD]}, headers=_bearer())
    assert resp.status_code == 401
    assert "bad signature" in resp.json()["errors"]["error"][0]["errorMessage"]


def test_rejected_before_body_is_read(client, registry_token):
    """Unauthenticated oversized writes get 401 (auth is the outermost middleware), not 413."""
    resp = client.post(CARDS, content=b"x" * (2 * 1024 * 1024), headers={"Content-Type": "application/json"})
    _assert_401(resp)


# ------------------------------------------------------------------- units --

def test_comparison_is_constant_time():
    with patch.object(mw.hmac, "compare_digest", wraps=mw.hmac.compare_digest) as spy:
        assert mw.bearer_token_matches(f"Bearer {TOKEN}", TOKEN) is True
        assert mw.bearer_token_matches("Bearer nope", TOKEN) is False
    assert spy.call_count == 2


@pytest.mark.parametrize("header", [None, "", "Bearer", "Token abc", "Bearer  "])
def test_malformed_headers_never_match(header):
    assert mw.bearer_token_matches(header, TOKEN) is False


def test_non_ascii_token_does_not_crash():
    assert mw.bearer_token_matches("Bearer tökén", "tökén") is True
    assert mw.bearer_token_matches("Bearer tökén", TOKEN) is False


@pytest.mark.parametrize("method,path,expected", [
    ("GET", CARDS, False), ("HEAD", CARDS, False), ("OPTIONS", CARDS, False),
    ("POST", f"{CARDS}/semantic-query", False), ("POST", f"{CARDS}/semantic-query/", False),
    ("POST", CARDS, True), ("PUT", f"{CARDS}/o/n", True), ("DELETE", f"{CARDS}/o/n", True),
    ("PATCH", f"{CARDS}/o/n", True),
])
def test_requires_write_auth(method, path, expected):
    assert mw.requires_write_auth(method, path) is expected


def test_resolve_write_token(monkeypatch):
    monkeypatch.setenv("TOSSI_REGISTRY_TOKEN", "  ")
    monkeypatch.setenv("TOSSI_AGENT_TOKEN", " agent ")
    assert mw.resolve_write_token() == "agent"
    monkeypatch.delenv("TOSSI_AGENT_TOKEN")
    assert mw.resolve_write_token() == ""
