"""Adversarial and contract tests for executable v0.5 reference behavior."""
import concurrent.futures
import copy
import hashlib
import hmac
import json
import sqlite3
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kiro_aftermath.app import create_app
from kiro_aftermath.core import digest
from kiro_aftermath.db import connect
from kiro_aftermath.impact import Edge, classify_impact
from kiro_aftermath.mcp_bridge import _loopback_url


def prepare(client, name="deploy-001", provider="MOCK_IDEMPOTENT"):
    response = client.post("/v1/operations/prepare", json={
        "business_operation_id": name, "provider": provider,
        "payload": {"service": "api", "revision": 7},
    })
    assert response.status_code == 200, response.text
    return response.json()


def dispatch(client, operation_id, key_mode="INITIAL", **extra):
    return client.post("/v1/actions/dispatch", json={
        "operation_id": operation_id, "key_mode": key_mode, **extra,
    })


def knowledge(client, operation_id):
    return client.get(f"/v1/operations/{operation_id}/knowledge").json()


def test_unsafe_provider_timeout_never_entitles_retry(client):
    op = prepare(client, provider="MOCK_UNSAFE")["operation_id"]
    assert dispatch(client, op, simulate_timeout_after_commit=True).status_code == 200
    assert knowledge(client, op)["effect_knowledge"] == "UNKNOWN"
    preview = client.post("/v1/actions/evaluate", json={
        "operation_id": op, "key_mode": "SAME_KEY",
    }).json()
    assert preview["verdict"] != "ADMIT"
    assert dispatch(client, op, "SAME_KEY").status_code == 409
    assert client.post(f"/v1/operations/{op}/observe").json()["observed_count"] == 1
    assert dispatch(client, op, "FRESH_KEY").status_code == 409


def test_timeout_before_provider_never_proves_absence(client):
    op = prepare(client)["operation_id"]
    res = dispatch(client, op, simulate_timeout_before_provider=True)
    assert res.status_code == 200
    assert res.json()["dispatch_state"] == "CHANNEL_TIMEOUT"
    zero = client.post(f"/v1/operations/{op}/observe").json()
    assert zero["observed_count"] == 0
    assert zero["effect_knowledge"] == "UNKNOWN"
    assert zero["absence_proven"] is False
    assert dispatch(client, op, "FRESH_KEY").status_code == 409
    assert dispatch(client, op, "SAME_KEY").status_code == 200
    one = client.post(f"/v1/operations/{op}/observe").json()
    assert one["effect_knowledge"] == "EFFECT_CONFIRMED"
    assert one["multiplicity"] == "ONE"


def test_competing_dispatches_create_at_most_one_remote_effect(tmp_path):
    app = create_app(str(tmp_path / "ledger.db"), str(tmp_path / "provider.db"), "test-secret")
    header = {"Authorization": "Bearer test-secret", "X-Tenant": "tenant-A", "X-Principal": "alice"}
    with TestClient(app) as client:
        op = client.post("/v1/operations/prepare", headers=header,
                         json={"business_operation_id": "concurrency", "payload": {"x": 1}}).json()["operation_id"]
    def send(_):
        with TestClient(app) as c:
            r = c.post("/v1/actions/dispatch", headers=header, json={
                "operation_id": op, "key_mode": "INITIAL",
                "simulate_timeout_after_commit": True,
            })
            return r.status_code
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as pool:
        statuses = list(pool.map(send, range(24)))
    assert statuses.count(200) == 1, statuses
    with connect(str(tmp_path / "provider.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0] == 1
    with connect(str(tmp_path / "ledger.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM decisions WHERE verdict='ADMIT'").fetchone()[0] == 1


def test_prepare_rejects_cross_principal_same_global_identity(client):
    prepare(client)
    new = client.post("/v1/operations/prepare", headers={"X-Principal": "bob"}, json={
        "business_operation_id": "deploy-001", "payload": {"service": "api", "revision": 7},
    })
    assert new.status_code == 409
    assert new.json()["detail"] == "BUSINESS_OPERATION_ALREADY_RESERVED"


def test_cross_tenant_data_isolated_in_demo_ledger(client):
    op = prepare(client)["operation_id"]
    response = client.get(f"/v1/operations/{op}/knowledge", headers={"X-Tenant": "tenant-B"})
    assert response.status_code == 404
    # Caveat: headers are not cryptographically authenticated in this LOCAL DEMO.


def test_recovery_proposal_is_not_dispatch(client, tmp_path):
    op = prepare(client)["operation_id"]
    result = client.get(f"/v1/operations/{op}/recovery-plan").json()
    assert result["execute_automatically"] is False
    assert "DISPATCH_INITIAL" in result["proposal"]
    with connect(str(tmp_path / "provider.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0] == 0


def test_reconcile_reads_provider_only(client, tmp_path):
    op = prepare(client)["operation_id"]
    result = client.post(f"/v1/operations/{op}/reconcile").json()
    assert result["remote_mutation_performed"] is False
    assert result["observation"]["effect_knowledge"] == "UNKNOWN"
    with connect(str(tmp_path / "provider.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0] == 0


def test_cases_scoped_certificates_and_hmac(client):
    op = prepare(client)["operation_id"]
    case = client.post("/v1/cases/open", json={
        "title": "Uncertain deployment", "operation_ids": [op],
    }).json()
    cert = client.get(f"/v1/cases/{case['case_id']}/certificate").json()
    assert cert["payload"]["status"] == "UNRESOLVED_UNKNOWN"
    assert cert["payload"]["obligations_certified"] is False
    assert cert["is_provider_signature"] is False
    expected = hmac.new(b"test-signing-secret", cert["digest"].encode(), hashlib.sha256).hexdigest()
    assert hmac.compare_digest(cert["authenticator"], expected)
    assert cert["digest"] == digest(cert["payload"])
    dispatch(client, op, simulate_timeout_after_commit=True)
    client.post(f"/v1/operations/{op}/observe")
    cert2 = client.get(f"/v1/cases/{case['case_id']}/certificate").json()
    assert cert2["payload"]["status"] == "EFFECTS_OBSERVED_IN_SIMULATOR"
    assert cert2["payload"]["obligations_certified"] is False


def test_external_checkpoint_never_claims_native_kiro_checkpoint(client):
    op = prepare(client)["operation_id"]
    r = client.post("/v1/checkpoints", json={"marker": "before-dispatch", "operation_ids": [op]})
    assert r.status_code == 200
    assert r.json()["is_native_kiro_checkpoint"] is False
    retrieved = client.get(f"/v1/checkpoints/{r.json()['checkpoint_id']}").json()
    assert retrieved["knowledge"][op]["effect_knowledge"] == "UNKNOWN"


def test_signed_handoff_cannot_transfer_dispatch_authority(client, tmp_path):
    op = prepare(client)["operation_id"]
    handoff = client.post("/v1/handoffs", json={"operation_id": op}).json()
    assert handoff["payload"]["authority_transferred"] is False
    assert handoff["payload"]["permitted_by_handoff"] == ["READ_ONLY_INSPECTION"]
    recovered = client.get(f"/v1/handoffs/{handoff['payload']['handoff_id']}")
    assert recovered.status_code == 200
    # Tamper stored snapshot. The MAC must catch the change.
    with connect(str(tmp_path / "ledger.db")) as db:
        data = copy.deepcopy(handoff)
        data["payload"]["authority_transferred"] = True
        db.execute("UPDATE handoffs SET payload_json=? WHERE handoff_id=?",
                   (json.dumps(data), handoff["payload"]["handoff_id"]))
    assert client.get(f"/v1/handoffs/{handoff['payload']['handoff_id']}").status_code == 409


def test_handoff_expiry_is_enforced(client, tmp_path):
    op = prepare(client)["operation_id"]
    h = client.post("/v1/handoffs", json={"operation_id": op}).json()
    with connect(str(tmp_path / "ledger.db")) as db:
        db.execute("UPDATE handoffs SET expires_at='2000-01-01T00:00:00+00:00' WHERE handoff_id=?",
                   (h["payload"]["handoff_id"],))
    # Changing only the denormalized column is tampering, not a legitimate expiry.
    assert client.get(f"/v1/handoffs/{h['payload']['handoff_id']}").status_code == 409


def test_positive_independence_closure_propagates_unknown():
    result = classify_impact(
        nodes=["fault", "maybe", "derived", "isolated"], seeds=["fault"],
        edges=[Edge("fault", "maybe", "POSSIBLE"), Edge("maybe", "derived", "PROVEN")],
        certified_independent=["maybe", "derived", "isolated"],
    )
    assert result == {"derived": "MAYBE_AFFECTED", "fault": "RECHECK_REQUIRED",
                      "isolated": "PRESERVABLE", "maybe": "MAYBE_AFFECTED"}


def test_hidden_parent_prohibits_preservation():
    result = classify_impact(nodes=["unproven", "child"], seeds=[],
                             edges=[Edge("unproven", "child")],
                             certified_independent=["child"])
    assert result["child"] == "UNRESOLVED"


def test_untrusted_graph_api_never_certifies_independence(client):
    r = client.post("/v1/impact/explain", json={
        "nodes": ["unrelated"], "seeds": ["incident"], "edges": [],
    })
    assert r.status_code == 200
    assert r.json()["classification"]["unrelated"] == "UNRESOLVED"
    assert r.json()["can_assert_preservation"] is False


def test_unsupported_real_provider_fails_closed(client):
    r = client.post("/v1/operations/prepare", json={
        "provider": "STRIPE", "business_operation_id": "never-send",
        "payload": {"amount_minor": 100},
    })
    assert r.status_code == 422
    capabilities = client.get("/v1/providers/STRIPE/capabilities").json()
    assert capabilities["can_dispatch"] is False


def test_mcp_bridge_rejects_non_loopback_targets():
    for value in ["https://127.0.0.1:8765", "http://example.com:8765",
                  "http://127.0.0.1.attacker.com:8765", "http://localhost:8765/path",
                  "http://user:pass@localhost:8765", "http://localhost:8765/?x=1"]:
        with pytest.raises(ValueError):
            _loopback_url(value)
    assert _loopback_url("http://127.0.0.1:8765") == "http://127.0.0.1:8765"


def test_static_lab_and_schema_exposed(client):
    page = client.get("/demo")
    assert page.status_code == 200
    assert "Ghost Operations Lab" in page.text
    assert '/cdn-cgi/' not in page.text
    assert 'type="fe051423' not in page.text
    assert '<script defer src="/assets/app.js"></script>' in page.text
    spec = client.get("/openapi.json").json()
    assert "/v1/operations/prepare" in spec["paths"]
    assert "/v1/handoffs" in spec["paths"]
    assert "/v1/impact/explain" in spec["paths"]


def test_floating_point_digest_is_rejected_on_prepare(client):
    r = client.post("/v1/operations/prepare", json={
        "business_operation_id": "bad-floating-amount", "payload": {"amount": 12.55},
    })
    assert r.status_code == 422
    assert r.json()["detail"] == "CANONICAL_PAYLOAD_INVALID"


def test_no_duplicate_from_mock_repeated_same_key_without_observation(client, tmp_path):
    op = prepare(client)["operation_id"]
    dispatch(client, op, simulate_timeout_after_commit=True)
    for _ in range(3):
        assert dispatch(client, op, "SAME_KEY").status_code == 200
    with connect(str(tmp_path / "provider.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0] == 1


def test_invalid_fault_mode_rejected_without_dispatch(client, tmp_path):
    op = prepare(client)["operation_id"]
    res = dispatch(client, op, simulate_timeout_before_provider=True,
                   simulate_timeout_after_commit=True)
    assert res.status_code == 422
    with connect(str(tmp_path / "provider.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0] == 0


def test_handoff_expiry_column_cannot_be_extended_without_mac(client, tmp_path):
    op = prepare(client)["operation_id"]
    h = client.post("/v1/handoffs", json={"operation_id": op}).json()
    with connect(str(tmp_path / "ledger.db")) as db:
        db.execute("UPDATE handoffs SET expires_at='2099-01-01T00:00:00+00:00' WHERE handoff_id=?",
                   (h["payload"]["handoff_id"],))
    response = client.get(f"/v1/handoffs/{h['payload']['handoff_id']}")
    assert response.status_code == 409
    assert response.json()["detail"] == "HANDOFF_EXPIRY_INTEGRITY_FAILURE"


def test_mock_contradictory_followup_read_is_conflict(client, tmp_path):
    op = prepare(client)["operation_id"]
    dispatch(client, op)
    first = client.post(f"/v1/operations/{op}/observe").json()
    assert first["effect_knowledge"] == "EFFECT_CONFIRMED"
    with connect(str(tmp_path / "provider.db")) as db:
        db.execute("DELETE FROM remote_effects")
    second = client.post(f"/v1/operations/{op}/observe").json()
    assert second["effect_knowledge"] == "CONFLICTING_EVIDENCE"
    assert dispatch(client, op, "SAME_KEY").status_code == 409


def test_case_certificate_and_recovery_proposal_do_not_hide_duplicates(client, tmp_path):
    op = prepare(client, provider="MOCK_UNSAFE")["operation_id"]
    first = dispatch(client, op, simulate_timeout_after_commit=True)
    assert first.status_code == 200
    # Test-only injection: simulate a second remote effect that bypassed gateway.
    with connect(str(tmp_path / "ledger.db")) as db:
        token = db.execute("SELECT correlation_token FROM prepared_effects WHERE operation_id=?",
                           (op,)).fetchone()[0]
        row = db.execute("SELECT request_digest FROM operations WHERE operation_id=?", (op,)).fetchone()
    with connect(str(tmp_path / "provider.db")) as db:
        db.execute("INSERT INTO remote_effects VALUES (?,?,?,?,?,?)",
                   ("MOCK_UNSAFE", "mock-account", "other-remote-key", token, "unexpected-external-id", row[0]))
    observed = client.post(f"/v1/operations/{op}/observe").json()
    assert observed["effect_knowledge"] == "CONFLICTING_EVIDENCE"
    assert observed["observed_count"] == 2
    proposal = client.get(f"/v1/operations/{op}/recovery-plan").json()
    assert "CONTINUE_WITH_EXISTING_EFFECT" not in proposal["proposal"]
    case = client.post("/v1/cases/open", json={"title": "duplicate", "operation_ids": [op]}).json()
    certificate = client.get(f"/v1/cases/{case['case_id']}/certificate").json()
    assert certificate["payload"]["status"] == "CONFLICTING_OR_DUPLICATE_EFFECTS"


def test_mcp_all_nineteen_tools_registered_with_sdk_stub(monkeypatch):
    import sys
    import types
    from kiro_aftermath import mcp_bridge
    names = []
    run_calls = []

    class FakeMCP:
        def __init__(self, name):
            self.name = name
        def tool(self, *, name):
            def register(fn):
                names.append(name)
                return fn
            return register
        def run(self, *, transport):
            run_calls.append(transport)

    root = types.ModuleType("mcp")
    server = types.ModuleType("mcp.server")
    fastmcp = types.ModuleType("mcp.server.fastmcp")
    fastmcp.FastMCP = FakeMCP
    monkeypatch.setitem(sys.modules, "mcp", root)
    monkeypatch.setitem(sys.modules, "mcp.server", server)
    monkeypatch.setitem(sys.modules, "mcp.server.fastmcp", fastmcp)
    mcp_bridge.main()
    assert len(names) == 19
    assert len(set(names)) == 19
    assert names[0] == "aftermath_open_case"
    assert names[-1] == "aftermath_get_receipt"
    assert run_calls == ["stdio"]


def test_orphan_barrier_release_never_proves_remote_absence(client, tmp_path, monkeypatch):
    op = prepare(client)["operation_id"]
    from conftest import interrupted_dispatch
    interrupted_dispatch(client, op, monkeypatch)
    pending = client.post("/v1/actions/evaluate", json={"operation_id": op, "key_mode": "SAME_KEY"})
    assert pending.json()["verdict"] == "NEED_OBSERVATION"
    marked = client.post(f"/v1/operations/{op}/mark-uncertain")
    assert marked.status_code == 200
    assert marked.json()["absence_proven"] is False
    assert marked.json()["reclassified_attempts"] == 1
    assert client.post("/v1/actions/evaluate", json={"operation_id": op, "key_mode": "SAME_KEY"}).json()["verdict"] == "ADMIT"
    assert dispatch(client, op, "SAME_KEY").status_code == 200
    with connect(str(tmp_path / "provider.db")) as db:
        assert db.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0] == 1


def test_orphan_release_cannot_enable_unsafe_provider_retry(client, tmp_path, monkeypatch):
    op = prepare(client, provider="MOCK_UNSAFE")["operation_id"]
    from conftest import interrupted_dispatch
    interrupted_dispatch(client, op, monkeypatch)
    marked = client.post(f"/v1/operations/{op}/mark-uncertain")
    assert marked.json()["reclassified_attempts"] == 1
    assert dispatch(client, op, "SAME_KEY").status_code == 409


def test_handoff_signed_expiry_really_expires(client, monkeypatch):
    import importlib
    from datetime import timedelta
    module = importlib.import_module('kiro_aftermath.app')
    op = prepare(client)['operation_id']
    handoff = client.post('/v1/handoffs', json={
        'operation_id': op, 'expires_in_seconds': 30,
    }).json()
    real_now = module._utc_now()
    monkeypatch.setattr(module, '_utc_now', lambda: real_now + timedelta(seconds=31))
    response = client.get(f"/v1/handoffs/{handoff['payload']['handoff_id']}")
    assert response.status_code == 410
    assert response.json()['detail'] == 'HANDOFF_EXPIRED'
