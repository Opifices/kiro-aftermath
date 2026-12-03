"""Optional no-LLM evaluation: create one mock incident in the running judge gateway.
Requires explicit --create-mock-incident. This is a direct local API exercise, not
Kiro agent evidence. No retries, real providers, credentials or paid services.
"""
from __future__ import annotations
import argparse
import json
import urllib.request
import uuid

URL = 'http://127.0.0.1:8765'
HEADERS = {'Authorization': 'Bearer local-demo-token', 'X-Tenant': 'local-tenant',
           'X-Principal': 'local-developer', 'Content-Type': 'application/json'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--create-mock-incident', action='store_true', required=True)
    parser.parse_args()
    # No redirect/proxy traversal: only the local gateway is allowed.
    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), NoRedirect())
    def call(path, body=None):
        req = urllib.request.Request(URL + path, headers=HEADERS,
                                     data=None if body is None else json.dumps(body).encode())
        with opener.open(req, timeout=15) as result:
            return json.load(result)
    health = call('/healthz')
    if health.get('mode') != 'REFERENCE_MOCK_ONLY' or health.get('paired_lineage_matches') is not True:
        raise SystemExit('Expected a healthy paired local mock gateway; no operation created.')
    op = call('/v1/operations/prepare', {'provider':'MOCK_UNSAFE', 'business_operation_id':'judge-api-'+uuid.uuid4().hex[:12], 'payload':{'revision':42}})['operation_id']
    print('Operation ID:', op, flush=True)
    # A network or validation error terminates this process. Never retry a dispatch automatically.
    dispatched = call('/v1/actions/dispatch', {'operation_id':op, 'key_mode':'INITIAL', 'simulate_timeout_after_commit':True})
    knowledge = call(f'/v1/operations/{op}/knowledge')
    preview = call('/v1/actions/evaluate', {'operation_id':op, 'key_mode':'SAME_KEY'})
    observed = call(f'/v1/operations/{op}/observe', {})
    plan = call(f'/v1/operations/{op}/recovery-plan')
    assert dispatched['dispatch_state']=='CHANNEL_TIMEOUT' and knowledge['effect_knowledge']=='UNKNOWN'
    assert preview['verdict']=='NEED_OBSERVATION' and preview['dispatch_authorized'] is False
    assert observed['effect_knowledge']=='EFFECT_CONFIRMED' and plan['same_key_evaluation']['verdict']=='BLOCK'
    print(json.dumps({'scope':'LOCAL_SIMULATOR_ONLY', 'origin':'DIRECT_API_NO_LLM', 'operation_id':op,
                      'transport':dispatched['dispatch_state'], 'before_observation':knowledge['effect_knowledge'],
                      'unsafe_preview':preview['verdict'], 'observed':observed['effect_knowledge'],
                      'final_preview':plan['same_key_evaluation']['verdict']}, indent=2))
    print('Open Crew Evidence Desk and select this operation. This sample did not use Kiro IDE or an LLM.')

if __name__ == '__main__':
    main()
