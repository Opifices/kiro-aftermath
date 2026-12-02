"""Adversarial release gates against the executable, not the historical model."""
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import json
from pathlib import Path
import sqlite3

import pytest
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app
from kiro_aftermath.core import safe_retry
from kiro_aftermath.db import connect
from kiro_aftermath.providers import MockProvider

HEADERS = {"Authorization": "Bearer test-secret", "X-Tenant": "tenant-A", "X-Principal": "alice"}
BODY = {"provider": "MOCK_UNSAFE", "business_operation_id": "recovery-case", "payload": {"amount_minor": 1250}}


def open_client(ledger, provider, secret="test-secret"):
    return TestClient(create_app(str(ledger), str(provider), secret), headers={**HEADERS, "Authorization": "Bearer " + secret})


def prepare(client, body=BODY):
    r = client.post("/v1/operations/prepare", json=body)
    assert r.status_code == 200, r.text
    return r.json()


def dispatch(client, op, **kwargs):
    return client.post("/v1/actions/dispatch", json={"operation_id": op, **kwargs})


def observe(client, op):
    r = client.post(f"/v1/operations/{op}/observe")
    assert r.status_code == 200, r.text
    return r.json()


@pytest.mark.parametrize("provider_type", ["MOCK_UNSAFE", "MOCK_IDEMPOTENT"])
def test_lost_ledger_reconstructs_correlation_but_disables_dispatch(tmp_path, provider_type):
    remote = tmp_path / "remote.db"
    body = {**BODY, "provider": provider_type}
    with open_client(tmp_path / "ledger.db", remote) as first:
        original = prepare(first, body)
        assert dispatch(first, original["operation_id"], simulate_timeout_after_commit=True).status_code == 200
    with open_client(tmp_path / "replacement.db", remote) as rebuilt:
        recovered = prepare(rebuilt, body)
        assert recovered["external_key"] == original["external_key"]
        assert recovered["correlation_token"] == original["correlation_token"]
        assert dispatch(rebuilt, recovered["operation_id"]).status_code == 409
        seen = observe(rebuilt, recovered["operation_id"])
        assert seen["historical_multiplicity"] == "ONE"
        assert seen["evidence_validity"] == "CONTINUITY_UNPROVEN"
        assert seen["effect_knowledge"] == "UNKNOWN"
        assert rebuilt.get("/healthz").json()["paired_lineage_matches"] is False
    with connect(str(remote)) as db:
        assert db.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0] == 1


def test_old_ledger_snapshot_cannot_repeat_prior_initial_send(tmp_path):
    ledger, remote, snapshot = (tmp_path / x for x in ("ledger.db", "remote.db", "snapshot.db"))
    with open_client(ledger, remote) as first:
        with sqlite3.connect(ledger) as source, sqlite3.connect(snapshot) as dest:
            source.backup(dest)
        original = prepare(first)
        assert dispatch(first, original["operation_id"], simulate_timeout_after_commit=True).status_code == 200
    with open_client(snapshot, remote) as restored:
        new = prepare(restored)
        result = dispatch(restored, new["operation_id"])
        assert result.status_code == 409
        assert result.json()["detail"]["reason_code"] == "PRIOR_DISPATCH_WITNESS"
        assert observe(restored, new["operation_id"])["multiplicity"] == "ONE"


def test_receiver_loss_blocks_even_same_key_retry(tmp_path):
    ledger, remote = tmp_path / "ledger.db", tmp_path / "remote.db"
    with open_client(ledger, remote) as first:
        original = prepare(first, {**BODY, "provider": "MOCK_IDEMPOTENT"})
        assert dispatch(first, original["operation_id"], simulate_timeout_after_commit=True).status_code == 200
    with open_client(ledger, tmp_path / "replacement.db") as rebuilt:
        r = dispatch(rebuilt, original["operation_id"], key_mode="SAME_KEY")
        assert r.status_code == 409 and r.json()["detail"]["reason_code"] == "LEDGER_CONTINUITY_UNPROVEN"


def test_token_rotation_does_not_change_operation_identity(tmp_path):
    remote, ledger = tmp_path / "remote.db", tmp_path / "ledger.db"
    with open_client(ledger, remote) as c:
        original = prepare(c)
    with open_client(ledger, remote, "rotated") as c:
        assert prepare(c)["external_key"] == original["external_key"]
        assert dispatch(c, original["operation_id"]).status_code == 200


def test_non_owner_cannot_dispatch_or_observe(client):
    op = prepare(client)["operation_id"]
    for path, body in [("/v1/actions/dispatch", {"operation_id": op}), (f"/v1/operations/{op}/observe", None), ("/v1/actions/evaluate", {"operation_id": op})]:
        assert client.post(path, json=body, headers={"X-Principal": "bob"}).status_code == 404
    assert client.get(f"/v1/operations/{op}/knowledge", headers={"X-Principal": "bob"}).status_code == 404


def insert_candidate(tmp_path, prepared, request_digest):
    with connect(str(tmp_path / "provider.db")) as db:
        db.execute("INSERT INTO remote_effects VALUES(?,?,?,?,?,?)", ("MOCK_UNSAFE", "mock-account", prepared["external_key"], prepared["correlation_token"], "prior-effect", request_digest))


def test_wrong_digest_is_conflict_not_confirmed(client, tmp_path):
    p = prepare(client)
    insert_candidate(tmp_path, p, "sha256:" + "0" * 64)
    assert observe(client, p["operation_id"])["effect_knowledge"] == "CONFLICTING_EVIDENCE"
    assert dispatch(client, p["operation_id"]).status_code == 409


def test_confirmed_effect_blocks_initial_without_local_attempt(client, tmp_path):
    p = prepare(client)
    insert_candidate(tmp_path, p, p["request_digest"])
    assert observe(client, p["operation_id"])["effect_knowledge"] == "EFFECT_CONFIRMED"
    r = dispatch(client, p["operation_id"])
    assert r.status_code == 409 and r.json()["detail"]["reason_code"] == "EFFECT_ALREADY_CONFIRMED"


def test_observations_arriving_out_of_order_use_provider_revision(client, monkeypatch):
    p = prepare(client)
    op = p["operation_id"]
    acquired, release = Event(), Event()
    original = MockProvider.observe
    def delayed(self, **kw):
        value = original(self, **kw)
        if value["observed_count"] == 0:
            acquired.set()
            assert release.wait(5)
        return value
    monkeypatch.setattr(MockProvider, "observe", delayed)
    with ThreadPoolExecutor(max_workers=2) as pool:
        future = pool.submit(observe, client, op)
        try:
            assert acquired.wait(5)
            assert dispatch(client, op).status_code == 200
            newer = observe(client, op)
            assert newer["effect_knowledge"] == "EFFECT_CONFIRMED"
        finally:
            release.set()
        older = future.result(timeout=5)
    assert older["provider_revision"] < newer["provider_revision"]
    assert older["effect_knowledge"] == "EFFECT_CONFIRMED"
    assert client.get(f"/v1/operations/{op}/knowledge").json()["multiplicity"] == "ONE"


def test_handoff_metadata_tampering_is_rejected(client, tmp_path):
    op = prepare(client)["operation_id"]
    h = client.post("/v1/handoffs", json={"operation_id": op}).json()
    h["is_provider_signature"] = True
    h["authenticator_type"] = "VENDOR_SIGNATURE"
    hid = h["payload"]["handoff_id"]
    with connect(str(tmp_path / "ledger.db")) as db:
        db.execute("UPDATE handoffs SET payload_json=? WHERE handoff_id=?", (json.dumps(h), hid))
    assert client.get(f"/v1/handoffs/{hid}").status_code == 409


def test_contradictory_absence_and_possible_duplicate_never_admitted():
    assert safe_retry(effect="ABSENCE_PROVEN", same_key=False, dedup_proven=False, params_equal=True, window_proven=False, duplicate_possible=True, absence_proven=True)[0] != "ADMIT"


def test_timeline_event_links_exact_observation_and_keeps_evidence(client):
    op = prepare(client)["operation_id"]
    dispatch(client, op)
    result = observe(client, op)
    timeline = client.get(f"/v1/operations/{op}/timeline").json()
    event = next(e for e in timeline["events"] if e["event_type"] == "PROVIDER_OBSERVATION")
    assert event["observation_id"] == result["observation_id"] == timeline["observations"][0]["observation_id"]
    assert event["details"]["effect_ids"] == result["effect_ids"]


def test_tampered_binding_fails_closed(client, tmp_path):
    op = prepare(client)["operation_id"]
    with connect(str(tmp_path / "ledger.db")) as db:
        db.execute("UPDATE idempotency_bindings SET external_key='not-the-binding' WHERE operation_id=?", (op,))
    assert dispatch(client, op).status_code == 409
