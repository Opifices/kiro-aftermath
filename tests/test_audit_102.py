"""Regressions for the independent second audit. All damage is temporary."""
import pytest
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app
from kiro_aftermath.db import connect

@pytest.fixture
def env(tmp_path):
    l,p=map(str,(tmp_path/'ledger.db',tmp_path/'receiver.db'))
    with TestClient(create_app(l,p,'audit-token'),headers={'Authorization':'Bearer audit-token'},raise_server_exceptions=False) as c:
        yield c,l,p

def prepare(c, name='audit'):
    r=c.post('/v1/operations/prepare',json={'business_operation_id':name,'payload':{}})
    assert r.status_code==200,r.text
    return r.json()['operation_id']

def confirmed(c):
    op=prepare(c)
    assert c.post('/v1/actions/dispatch',json={'operation_id':op}).status_code==200
    assert c.post(f'/v1/operations/{op}/observe').json()['effect_knowledge']=='EFFECT_CONFIRMED'
    return op

@pytest.mark.parametrize('sql',[
    'DELETE FROM observations',
    "UPDATE observations SET outcome='UNKNOWN'",
    "UPDATE observations SET source='BOGUS'",
    "UPDATE observations SET observed_at='BOGUS'",
    "UPDATE observations SET observation_id='wrong'",
    "UPDATE observations SET evidence_json='bad'",
    "UPDATE events SET details_json='{}' WHERE event_type='PROVIDER_OBSERVATION'",
    "UPDATE events SET details_json='bad' WHERE event_type='PROVIDER_OBSERVATION'",
    "UPDATE events SET evidence_digest='wrong' WHERE event_type='PROVIDER_OBSERVATION'",
    "DELETE FROM events WHERE event_type='PROVIDER_OBSERVATION'",
    "INSERT INTO events SELECT tenant,'duplicate',operation_id,event_type,evidence_digest,occurred_at,details_json FROM events WHERE event_type='PROVIDER_OBSERVATION'",
])
def test_damaged_evidence_fails_closed(env,sql):
    c,l,p=env; op=confirmed(c); healthy=prepare(c,'healthy')
    with connect(l) as db: db.execute(sql)
    k=c.get(f'/v1/operations/{op}/knowledge'); assert k.status_code==200,k.text
    assert k.json()['evidence_validity']=='CONTINUITY_UNPROVEN'
    d=c.post('/v1/actions/evaluate',json={'operation_id':op,'key_mode':'SAME_KEY'})
    assert d.status_code==200 and not d.json()['dispatch_authorized']
    with connect(p) as db: db.execute('DELETE FROM remote_effects')
    assert c.post('/v1/actions/dispatch',json={'operation_id':op,'key_mode':'SAME_KEY'}).status_code==409
    with connect(p) as db: assert db.execute('SELECT count(*) FROM remote_effects').fetchone()[0]==0
    items=c.get('/v1/operations'); assert items.status_code==200,items.text
    byid={x['operation_id']:x for x in items.json()['operations']}
    assert byid[op]['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert byid[healthy]['evidence_validity']=='CURRENT_LOCAL_CHECK'
    t=c.get(f'/v1/operations/{op}/timeline'); assert t.status_code==409,t.text
    r=c.get(f'/v1/operations/{op}/receipt'); assert r.status_code==200 and r.json()['receipt']['knowledge']['evidence_validity']=='CONTINUITY_UNPROVEN'

@pytest.mark.parametrize('sql',[
    "UPDATE operations SET payload_json='bad'", "UPDATE operations SET payload_json='[]'", "UPDATE operations SET payload_json='{\"a\":1.5}'", "UPDATE operations SET payload_json='{\"a\":1,\"a\":2}'",
    "UPDATE idempotency_bindings SET request_digest='wrong'", 'DELETE FROM operation_contracts',
])
def test_binding_damage_isolated(env,sql):
    c,l,p=env; op=prepare(c)
    with connect(l) as db: db.execute(sql)
    healthy=prepare(c,'healthy')
    for path in ('knowledge','receipt','timeline','recovery-plan'):
        assert c.get(f'/v1/operations/{op}/{path}').status_code==409,path
    assert c.post('/v1/actions/dispatch',json={'operation_id':op}).status_code==409
    r=c.get('/v1/operations'); assert r.status_code==200,r.text
    items={x['operation_id']:x for x in r.json()['operations']}
    assert items[op]['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert items[healthy]['evidence_validity']=='CURRENT_LOCAL_CHECK'
    assert c.get('/healthz').json()['operation_evidence_checked'] is False

@pytest.mark.parametrize('path,raw',[
    ('operations/prepare',b'{"business_operation_id":NaN,"payload":{}}'),
    ('cases/open',br'{"title":"\ud800"}'),('checkpoints',br'{"marker":"\ud800"}'),
    ('operations/prepare',b'{"business_operation_id":"dup","payload":{"a":1,"a":2}}'),
    ('operations/prepare',b'{"business_operation_id":"inf","payload":{"a":Infinity}}'),
    ('operations/prepare',b'{"business_operation_id":"inf","payload":{"a":-Infinity}}'),
    ('operations/prepare',br'{"business_operation_id":"sur","payload":{"a":["\ud800"]}}'),
    ('operations/prepare',br'{"business_operation_id":"sur","payload":{"\ud800":1}}'),
])
def test_invalid_json_boundary(env,path,raw):
    c,l,p=env; r=c.post('/v1/'+path,content=raw,headers={'Content-Type':'application/json'})
    assert r.status_code in (400,422),r.text
    assert isinstance(r.json(),dict)
    with connect(l) as db:
        for table in ('operations','cases','checkpoints'):
            assert db.execute(f'SELECT count(*) FROM {table}').fetchone()[0]==0

def test_partial_loss_and_handoff_scope(env):
    c,l,p=env; op=confirmed(c)
    assert c.post(f'/v1/operations/{op}/observe').status_code==200
    assert c.get(f'/v1/operations/{op}/knowledge').json()['effect_knowledge']=='EFFECT_CONFIRMED'
    with connect(l) as db:
        db.execute('DELETE FROM observations WHERE observation_id=(SELECT observation_id FROM observations ORDER BY provider_revision LIMIT 1)')
    k=c.get(f'/v1/operations/{op}/knowledge').json(); assert k['evidence_validity']=='CONTINUITY_UNPROVEN'
    plan=c.get(f'/v1/operations/{op}/recovery-plan').json(); assert 'CONTINUE_WITH_EXISTING_EFFECT' not in plan['proposal']
    handoff=c.post('/v1/handoffs',json={'operation_id':op}).json()['payload']; assert handoff['authority_transferred'] is False and handoff['knowledge']['evidence_validity']=='CONTINUITY_UNPROVEN'
    case=c.post('/v1/cases/open',json={'title':'case','operation_ids':[op]}).json()['case_id']
    cert=c.get(f'/v1/cases/{case}/certificate').json()['payload']; assert cert['status']!='EFFECTS_OBSERVED_IN_SIMULATOR'
    assert c.post('/v1/actions/dispatch',json={'operation_id':op,'key_mode':'SAME_KEY'}).status_code==409

def test_empty_and_valid_unicode(env):
    c,l,p=env
    r=c.post('/v1/operations/prepare',json={'business_operation_id':'válido 🌍','payload':{'name':'café 🌍'}}); assert r.status_code==200,r.text
    op=r.json()['operation_id']; k=c.get(f'/v1/operations/{op}/knowledge').json(); assert k['source']=='NO_OBSERVATION' and k['evidence_validity']=='CURRENT_LOCAL_CHECK'
    for _ in range(2):
        k=c.post(f'/v1/operations/{op}/observe').json(); assert k['effect_knowledge']=='UNKNOWN' and k['absence_proven'] is False and k['evidence_validity']=='CURRENT_LOCAL_CHECK'
    assert c.post('/v1/cases/open',json={'title':'Caso válido 🌍'}).status_code==200
    assert c.post('/v1/checkpoints',json={'marker':'Estado válido 🌍'}).status_code==200

def test_existing_v100_pair_reopens(env):
    c,l,p=env; op=confirmed(c)
    original=c.get(f'/v1/operations/{op}/knowledge').json()
    with TestClient(create_app(l,p,'audit-token'),headers={'Authorization':'Bearer audit-token'}) as second:
        assert second.get(f'/v1/operations/{op}/knowledge').json()==original
        assert second.post('/v1/actions/dispatch',json={'operation_id':op,'key_mode':'SAME_KEY'}).status_code==409
    with connect(l) as db: assert db.execute('PRAGMA user_version').fetchone()[0]==100
