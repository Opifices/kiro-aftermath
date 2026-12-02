"""Reproducible in-process walk-through. No cloud account or server required.

Usage: python scripts/demo_scenario.py
"""
from __future__ import annotations

import json
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kiro_aftermath.app import create_app


def scenario(provider: str) -> dict:
    with tempfile.TemporaryDirectory() as folder:
        app = create_app(str(Path(folder) / 'ledger.db'),
                         str(Path(folder) / 'mock-provider.db'), 'example-secret')
        with TestClient(app) as client:
            client.headers.update({'Authorization': 'Bearer example-secret',
                                   'X-Tenant': 'demo', 'X-Principal': 'kiro-agent'})
            prep = client.post('/v1/operations/prepare', json={
                'provider': provider,
                'business_operation_id': 'release-service-42',
                'payload': {'service': 'payments-api', 'revision': 42},
            }).json()
            op = prep['operation_id']
            send = client.post('/v1/actions/dispatch', json={
                'operation_id': op, 'key_mode': 'INITIAL',
                'simulate_timeout_after_commit': True,
            }).json()
            unknown = client.get(f'/v1/operations/{op}/knowledge').json()
            retry = client.post('/v1/actions/evaluate', json={
                'operation_id': op, 'key_mode': 'SAME_KEY',
            }).json()
            observed = client.post(f'/v1/operations/{op}/observe').json()
            timeline = client.get(f'/v1/operations/{op}/timeline').json()
            assert send['dispatch_state'] == 'CHANNEL_TIMEOUT'
            assert unknown['effect_knowledge'] == 'UNKNOWN'
            assert observed['effect_knowledge'] == 'EFFECT_CONFIRMED'
            if provider == 'MOCK_IDEMPOTENT':
                assert retry['verdict'] == 'ADMIT'
            else:
                assert retry['verdict'] != 'ADMIT'
            return {'provider': provider, 'dispatch': send['dispatch_state'],
                    'before_observation': unknown['effect_knowledge'],
                    'retry_decision': retry['verdict'],
                    'after_observation': observed['effect_knowledge'],
                    'events': [e['event_type'] for e in timeline['events']],
                    'vendor_attestation': False}


if __name__ == '__main__':
    print(json.dumps({'idempotent': scenario('MOCK_IDEMPOTENT'),
                      'unsafe': scenario('MOCK_UNSAFE')}, indent=2))
