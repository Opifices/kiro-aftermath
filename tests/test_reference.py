import concurrent.futures
import copy
import hashlib
import hmac
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from kiro_aftermath.core import canonical_bytes, digest, safe_retry
from kiro_aftermath.db import connect

BODY={"business_operation_id":"purchase-001-refund","payload":{"amount_minor":1250,"currency":"EUR"}}


def prepare(client, body=None):
    response=client.post("/v1/operations/prepare",json=body or BODY)
    assert response.status_code==200,response.text
    return response.json()


def test_prepare_idempotency_and_real_digest(client):
    a=prepare(client)
    b=prepare(client)
    assert a["operation_id"]==b["operation_id"]
    assert a["external_key"]==b["external_key"]
    assert not a["replayed"] and b["replayed"]
    assert a["request_digest"].startswith("sha256:")
    assert len(a["request_digest"])==71


def test_conflicting_digest_same_business_identity_rejected(client):
    prepare(client)
    mutated=copy.deepcopy(BODY)
    mutated["payload"]["amount_minor"]=2500
    result=client.post("/v1/operations/prepare",json=mutated)
    assert result.status_code==409
    assert result.json()["detail"]=="BUSINESS_ID_REUSED_WITH_DIFFERENT_PARAMETERS"


def test_different_principal_cannot_reissue_global_business_effect(client):
    prepare(client)
    result=client.post("/v1/operations/prepare",json=BODY,headers={"X-Principal":"bob"})
    assert result.status_code==409
    assert result.json()["detail"]=="BUSINESS_OPERATION_ALREADY_RESERVED"


def test_mock_timeout_commit_unknown_then_observed(client):
    op=prepare(client)["operation_id"]
    assert client.get(f"/v1/operations/{op}/knowledge").json()["effect_knowledge"]=="UNKNOWN"
    dispatched=client.post("/v1/actions/dispatch",json={"operation_id":op,"key_mode":"INITIAL",
                                        "simulate_timeout_after_commit":True})
    assert dispatched.status_code==200,dispatched.text
    assert dispatched.json()["dispatch_state"]=="CHANNEL_TIMEOUT"
    assert dispatched.json()["effect_knowledge"]=="UNKNOWN"
    assert client.get(f"/v1/operations/{op}/knowledge").json()["effect_knowledge"]=="UNKNOWN"
    assert client.post(f"/v1/operations/{op}/observe").json()["effect_knowledge"]=="EFFECT_CONFIRMED"
    assert client.get(f"/v1/operations/{op}/knowledge").json()["multiplicity"]=="ONE"
    assert client.post("/v1/actions/evaluate",json={"operation_id":op,"key_mode":"FRESH_KEY"}).json()["verdict"]=="BLOCK"
    assert client.post("/v1/actions/evaluate",json={"operation_id":op,"key_mode":"SAME_KEY"}).json()["verdict"]=="BLOCK"
    timeline=client.get(f"/v1/operations/{op}/timeline").json()["events"]
    assert [r["event_type"] for r in timeline]==[
        "PREPARED","MAY_HAVE_BEEN_SENT","CHANNEL_TIMEOUT","PROVIDER_OBSERVATION"]


def test_same_key_retry_deduplicated_before_observation(client):
    op=prepare(client)["operation_id"]
    client.post("/v1/actions/dispatch",json={"operation_id":op,"key_mode":"INITIAL","simulate_timeout_after_commit":True})
    preview=client.post("/v1/actions/evaluate",json={"operation_id":op,"key_mode":"SAME_KEY"}).json()
    assert preview["verdict"]=="ADMIT"
    retry=client.post("/v1/actions/dispatch",json={"operation_id":op,"key_mode":"SAME_KEY"})
    assert retry.status_code==200,retry.text
    assert retry.json()["mock_provider_created_effect"] is False
    assert client.post(f"/v1/operations/{op}/observe").json()["multiplicity"]=="ONE"


def test_dry_run_is_not_contractual_and_evaluate_never_dispatches(client):
    op=prepare(client)["operation_id"]
    response=client.post("/v1/actions/evaluate",json={"operation_id":op,"key_mode":"INITIAL","dry_run":False})
    assert response.status_code==422
    result=client.post("/v1/actions/evaluate",json={"operation_id":op,"key_mode":"INITIAL"})
    assert result.json()["verdict"]=="ADMIT"
    assert client.get(f"/v1/operations/{op}/knowledge").json()["effect_knowledge"]=="UNKNOWN"


def test_missing_token_denied(client):
    unauth=client.post("/v1/operations/prepare",json=BODY,headers={"Authorization":"Bearer bad"})
    assert unauth.status_code==401


def test_receipt_has_real_digest_and_mac(client):
    op=prepare(client)["operation_id"]
    report=client.get(f"/v1/operations/{op}/receipt").json()
    assert digest(report["receipt"])==report["digest"]
    expected=hmac.new(b"test-signing-secret",report["digest"].encode(),"sha256").hexdigest()
    assert hmac.compare_digest(expected,report["authenticator"])
    assert report["is_provider_signature"] is False
    assert report["canonical_subset"]=="ASCII_KEYS_SAFE_INTS_v1"


def test_restricted_canonicalization_is_stable_and_rejects_floats():
    assert canonical_bytes({"b":1,"a":{"z":3,"y":2}})==canonical_bytes({"a":{"y":2,"z":3},"b":1})
    with pytest.raises(ValueError):
        canonical_bytes({"price":1.5})


def test_retry_truth_table():
    cases=[
        (dict(effect="UNKNOWN",same_key=True,dedup_proven=True,params_equal=True,window_proven=True,duplicate_possible=False,absence_proven=False),"ADMIT"),
        (dict(effect="UNKNOWN",same_key=False,dedup_proven=True,params_equal=True,window_proven=True,duplicate_possible=False,absence_proven=False),"BLOCK"),
        (dict(effect="UNKNOWN",same_key=True,dedup_proven=False,params_equal=True,window_proven=True,duplicate_possible=False,absence_proven=False),"NEED_OBSERVATION"),
        (dict(effect="UNKNOWN",same_key=True,dedup_proven=True,params_equal=True,window_proven=False,duplicate_possible=False,absence_proven=False),"NEED_OBSERVATION"),
        (dict(effect="EFFECT_CONFIRMED",same_key=True,dedup_proven=True,params_equal=True,window_proven=True,duplicate_possible=False,absence_proven=False),"BLOCK"),
    ]
    for given,expected in cases:
        assert safe_retry(**given)[0]==expected


def test_sqlite_constraints_and_fk(client, tmp_path):
    # The executable reference enforces external-key dedupe and binding/op consistency.
    op=prepare(client)
    with connect(str(tmp_path/"ledger.db")) as db:
        with pytest.raises(Exception):
            db.execute("INSERT INTO idempotency_bindings VALUES(?,?,?,?,?,?,?)",
                ("tenant-A","new-binding",op["operation_id"],"MOCK_IDEMPOTENT","mock-account",op["external_key"],op["request_digest"]))
        with pytest.raises(Exception):
            db.execute("INSERT INTO attempts VALUES(?,?,?,?,?,?)",
                ("tenant-A","bad-attempt",op["operation_id"],"non-existent-binding","MAY_HAVE_BEEN_SENT","x"))


def test_concurrent_prepare_chooses_one_stable_operation(tmp_path):
    from kiro_aftermath.app import create_app
    app=create_app(str(tmp_path/"ledger.db"),str(tmp_path/"provider.db"),"test-secret")
    headers={"Authorization":"Bearer test-secret","X-Tenant":"tenant-A","X-Principal":"alice"}
    def call():
        with TestClient(app) as api:
            r=api.post("/v1/operations/prepare",json=BODY,headers=headers)
            assert r.status_code==200,r.text
            return r.json()
    with concurrent.futures.ThreadPoolExecutor(max_workers=6) as pool:
        results=list(pool.map(lambda _:call(),range(12)))
    assert len({r["operation_id"] for r in results})==1
    assert len({r["external_key"] for r in results})==1


def test_openapi_contract_subset_does_not_advertise_dry_run():
    from kiro_aftermath.app import create_app
    from tempfile import TemporaryDirectory
    with TemporaryDirectory() as folder:
        app=create_app(str(Path(folder)/"a.db"),str(Path(folder)/"b.db"))
        spec=app.openapi()
        assert "/v1/operations/prepare" in spec["paths"]
        assert "/v1/actions/evaluate" in spec["paths"]
        schema=spec["components"]["schemas"]["EvaluateRequest"]
        assert "dry_run" not in schema["properties"]


def test_admit_decision_is_durable_before_mock_send(client, tmp_path):
    op=prepare(client)["operation_id"]
    response=client.post("/v1/actions/dispatch", json={"operation_id":op,"key_mode":"INITIAL",
                                                     "simulate_timeout_after_commit":True})
    assert response.status_code == 200
    with connect(str(tmp_path/"ledger.db")) as con:
        decision=con.execute("SELECT * FROM decisions WHERE tenant=? AND operation_id=?",
                             ("tenant-A",op)).fetchone()
        assert decision["verdict"]=="ADMIT"
        assert decision["action_digest"].startswith("sha256:")
