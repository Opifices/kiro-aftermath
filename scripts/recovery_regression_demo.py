"""Show recovery after ledger loss using the actual local API; no external effects."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app
from kiro_aftermath.db import connect


def main():
    with TemporaryDirectory(prefix="aftermath-recovery-") as tmp:
        p = Path(tmp)
        remote = str(p / "receiver.db")
        headers = {"Authorization": "Bearer example-secret", "X-Tenant": "demo", "X-Principal": "kiro-agent"}
        payload = {"provider": "MOCK_UNSAFE", "business_operation_id": "demo-recovery", "payload": {"service": "checkout-api", "revision": 42}}
        with TestClient(create_app(str(p / "original.db"), remote, "example-secret"), headers=headers) as client:
            first = client.post("/v1/operations/prepare", json=payload).json()
            send = client.post("/v1/actions/dispatch", json={"operation_id": first["operation_id"], "simulate_timeout_after_commit": True})
            assert send.status_code == 200 and send.json()["dispatch_state"] == "CHANNEL_TIMEOUT"
        with TestClient(create_app(str(p / "reconstructed.db"), remote, "example-secret"), headers=headers) as client:
            reconstructed = client.post("/v1/operations/prepare", json=payload).json()
            refusal = client.post("/v1/actions/dispatch", json={"operation_id": reconstructed["operation_id"]})
            observed = client.post(f"/v1/operations/{reconstructed['operation_id']}/observe").json()
            assert refusal.status_code == 409 and observed["historical_multiplicity"] == "ONE" and observed["evidence_validity"] == "CONTINUITY_UNPROVEN"
            assert first["correlation_token"] == reconstructed["correlation_token"]
        with connect(remote) as con:
            count = con.execute("SELECT COUNT(*) FROM remote_effects").fetchone()[0]
        assert count == 1
        print(json.dumps({"scope": "LOCAL_SIMULATION_ONLY", "original_dispatch": "CHANNEL_TIMEOUT", "ledger_reconstructed": True, "same_correlation": True, "dispatch_http_status": refusal.status_code, "reason": refusal.json()["detail"]["reason_code"], "effect_knowledge": observed["effect_knowledge"], "historical_knowledge": observed["historical_knowledge"], "evidence_validity": observed["evidence_validity"], "remote_effects": count}, indent=2))

if __name__ == "__main__":
    main()
