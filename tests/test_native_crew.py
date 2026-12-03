"""Crew adapter contract tests, not a substitute for real Crew host acceptance."""
import base64, hashlib, hmac, importlib.util, json, time
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app

root=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location('crew_adapter',root/'crew-app/backend/server.py')
backend=importlib.util.module_from_spec(spec);spec.loader.exec_module(backend)


def headers(path,kind='owner-session',ts=1000,secret='crew-test-secret'):
    body=hashlib.sha256(b'').hexdigest()
    sign=lambda x:hmac.new(secret.encode(),x.encode(),hashlib.sha256).hexdigest()
    claim={'issuedAt':ts,'kind':kind,'ownerId':'local-owner' if kind=='owner-session' else '', 'requestId':'a'*32,'version':1}
    encoded=base64.urlsafe_b64encode(json.dumps(claim,sort_keys=True,separators=(',',':')).encode()).decode().rstrip('=')
    return {'X-KiroCrew-Proxy':f'{ts}:'+sign(f'{ts}:GET:{path}:{body}'),'X-KiroCrew-Principal':encoded+'.'+sign('\n'.join(['kirocrew-proxy-principal-v1',str(ts),'GET',path,body,encoded]))}

@pytest.mark.parametrize('kind,valid',[('owner-session',True),('app-token',False),('agent-tool',False),('none',False)])
def test_crew_signed_owner(kind,valid):
    path='/api/operations'; assert backend.owner_request(headers(path,kind),path,'crew-test-secret',1000)==valid


def test_crew_refuses_bad_path_bad_secret_missing_or_stale_signatures():
    path='/api/operations'; h=headers(path)
    for hdr,target,key,now in [(h,path+'x','crew-test-secret',1000),(h,path,'wrong',1000),({},path,'crew-test-secret',1000),(h,path,'crew-test-secret',1061),({**h,'X-KiroCrew-Principal':'junk'},path,'crew-test-secret',1000)]:
        assert not backend.owner_request(hdr,target,key,now)


def test_native_projection_uses_same_operation_and_cannot_dispatch(tmp_path):
    h={'Authorization':'Bearer local-demo-token'}
    with TestClient(create_app(str(tmp_path/'ledger'),str(tmp_path/'receiver')),headers=h) as c:
        op=c.post('/v1/operations/prepare',json={'business_operation_id':'native-test','provider':'MOCK_UNSAFE','payload':{'revision':1}}).json()['operation_id']
        assert c.post('/v1/actions/dispatch',json={'operation_id':op,'simulate_timeout_after_commit':True}).json()['dispatch_state']=='CHANNEL_TIMEOUT'
        def read(path):
            r=c.get(path);assert r.status_code==200,r.text;return r.json()
        rows=backend.route('/api/operations',read)['operations'];assert rows[0]['operation_id']==op;assert rows[0]['effect_knowledge']=='UNKNOWN'
        plan=backend.route(f'/api/operations/{op}/plan',read);assert plan['authority']=='NONE';assert plan['same_key_preview']['verdict']!='ADMIT'
        assert c.post(f'/v1/operations/{op}/observe').json()['effect_knowledge']=='EFFECT_CONFIRMED'
        plan=backend.route(f'/api/operations/{op}/plan',read);assert plan['effect_knowledge']=='EFFECT_CONFIRMED';assert plan['same_key_preview']['verdict']=='BLOCK'
        hist=backend.route(f'/api/operations/{op}/timeline',read);assert hist['events'][-1]['event_type']=='PROVIDER_OBSERVATION';assert 'details' not in hist['events'][-1]
        for path in ['/api/dispatch',f'/api/operations/{op}/observe','/api/operations?url=http://external']:
            with pytest.raises(LookupError):backend.route(path,read)
        assert len(read(f'/v1/operations/{op}/timeline')['attempts'])==1


def test_only_local_receiver_config(monkeypatch):
    monkeypatch.setenv('AFTERMATH_API_URL','https://example.com:443');
    with pytest.raises(ValueError):backend.gateway_config()
    monkeypatch.setenv('AFTERMATH_API_URL','http://127.0.0.1:8765');assert backend.gateway_config()[:2]==('127.0.0.1',8765)


def test_no_standalone_showcase_in_release():
    assert not (root/'kiro_aftermath/showcase.py').exists()
    assert not (root/'Dockerfile').exists()
    assert 'kiro-aftermath-showcase' not in (root/'pyproject.toml').read_text()
    manifest=json.loads((root/'crew-app/app.json').read_text());assert manifest['backend']['signedPrincipal'] is True
    assert manifest['permissions']['network'] is False
    assert json.loads((root/'crew-app/agents/recovery-reviewer.json').read_text())['tools']==[]


def test_principal_claim_is_single_use_and_cache_bounded():
    path='/api/operations'; h=headers(path); cache=backend.PrincipalReplayCache(max_entries=1)
    assert backend.owner_request(h,path,'crew-test-secret',1000,cache)
    assert not backend.owner_request(h,path,'crew-test-secret',1000,cache)
    assert not cache.consume('b'*32,1000,1000)
    assert cache.consume('b'*32,1061,1061)
