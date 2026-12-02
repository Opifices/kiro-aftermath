"""Public showcase HTTP contract tests.

Exercises POST /api/run/{kind} through the FastAPI TestClient against the actual
public showcase app.  No mocked responses; no calls to run_scenario directly.
"""
import pytest
from fastapi.testclient import TestClient
from kiro_aftermath.showcase import app as showcase


@pytest.fixture(scope="module")
def client():
    with TestClient(showcase) as c:
        yield c


@pytest.mark.parametrize("kind", ["unsafe", "idempotent", "rollback"])
def test_http_200(client, kind):
    r = client.post(f"/api/run/{kind}")
    assert r.status_code == 200


@pytest.mark.parametrize("kind", ["unsafe", "idempotent", "rollback"])
def test_ephemeral_scope(client, kind):
    r = client.post(f"/api/run/{kind}")
    assert r.json()["scope"] == "EPHEMERAL_SIMULATOR_ONLY"


@pytest.mark.parametrize("kind,expected_provider", [
    ("unsafe",    "MOCK_UNSAFE"),
    ("idempotent","MOCK_IDEMPOTENT"),
    ("rollback",  "MOCK_IDEMPOTENT"),
])
def test_scenario_and_provider(client, kind, expected_provider):
    data = client.post(f"/api/run/{kind}").json()
    assert data["scenario"] == kind
    assert data["provider"] == expected_provider


@pytest.mark.parametrize("kind,expected_verdict", [
    # unsafe: provider has no retry guarantee -> NOT ADMIT
    ("unsafe",    "NEED_OBSERVATION"),
    # idempotent and rollback: same-key retry proven before observation -> ADMIT
    ("idempotent","ADMIT"),
    ("rollback",  "ADMIT"),
])
def test_same_key_verdict(client, kind, expected_verdict):
    stages = client.post(f"/api/run/{kind}").json()["stages"]
    # Stage index 2 is the evaluation/SAME_KEY retry stage.
    s2 = stages[2]
    # The status on the stage mirrors the evaluation verdict.
    assert s2["status"] == expected_verdict
    # The embedded evaluation object also carries the verdict.
    evaluation = s2["evidence"]["evaluation"]
    assert evaluation["verdict"] == expected_verdict


@pytest.mark.parametrize("kind", ["unsafe", "idempotent", "rollback"])
def test_exactly_one_effect_observed(client, kind):
    stages = client.post(f"/api/run/{kind}").json()["stages"]
    # Stage index 3 is the independent observation stage.
    s3 = stages[3]
    assert s3["evidence"]["observed_count"] == 1


@pytest.mark.parametrize("kind", ["unsafe", "idempotent", "rollback"])
def test_effect_confirmed_after_observation(client, kind):
    stages = client.post(f"/api/run/{kind}").json()["stages"]
    s3 = stages[3]
    assert s3["status"] == "EFFECT_CONFIRMED"
    assert s3["evidence"]["effect_knowledge"] == "EFFECT_CONFIRMED"


def test_rollback_final_stage_continuity_unproven(client):
    stages = client.post("/api/run/rollback").json()["stages"]
    # Rollback produces a 6th stage after receiver history is deleted.
    assert len(stages) == 6
    s5 = stages[5]
    assert s5["status"] == "CONTINUITY_UNPROVEN"
    assert s5["evidence"]["knowledge"]["evidence_validity"] == "CONTINUITY_UNPROVEN"


def test_rollback_dispatch_refused_without_authorization(client):
    stages = client.post("/api/run/rollback").json()["stages"]
    s5 = stages[5]
    refusal_detail = s5["evidence"]["refusal"]["detail"]
    # dispatch_authorized must be False; verdict must not be ADMIT.
    assert refusal_detail["dispatch_authorized"] is False
    assert refusal_detail["verdict"] != "ADMIT"
