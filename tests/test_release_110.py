"""Acceptance regressions for v1.0.3 re-audit; temporary stores only."""
from itertools import product
import json, sqlite3
import pytest
from kiro_aftermath.db import connect
from kiro_aftermath.providers import MockProvider
from test_audit_102 import env, prepare, confirmed
from test_audit_103 import send, inspect, evaluate

@pytest.mark.parametrize('checks', list(product((False, True), repeat=3)))
def test_KA101_all_read_orders(env, monkeypatch, checks):
    c,l,p=env; op=prepare(c)
    assert send(c,op,simulate_timeout_before_provider=True).status_code==200
    original=MockProvider.history_matches
    observed=[]
    def injected(self, **kw):
        assert original(self,**kw)
        value=checks[len(observed)] if len(observed)<3 else True
        observed.append(value); return value
    monkeypatch.setattr(MockProvider,'history_matches',injected)
    plan=c.get(f'/v1/operations/{op}/recovery-plan').json()
    assert len(observed)==3
    assert plan['same_key_evaluation']['dispatch_authorized'] is all(checks)
    assert plan['evidence_validity']==('CURRENT_LOCAL_CHECK' if all(checks) else 'CONTINUITY_UNPROVEN')
    assert plan['same_key_evaluation']['evidence_validity']==plan['evidence_validity']
    if not all(checks): assert plan['proposal']==['OBSERVE','HUMAN_HANDOFF','ABSTAIN']
    assert evaluate(c,op).json()['dispatch_authorized'] is True

@pytest.mark.parametrize('column',['effect_id','request_digest','external_key','correlation_token'])
def test_KA106_invalid_receiver_type(env,column):
    c,l,p=env; op=prepare(c); assert send(c,op).status_code==200
    with connect(p) as con: con.execute(f'UPDATE remote_effects SET {column}=?',(sqlite3.Binary(b'\xff'),))
    assert inspect(c,op)['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert evaluate(c,op).json()['dispatch_authorized'] is False
    assert send(c,op,'SAME_KEY').status_code==409
    assert c.post(f'/v1/operations/{op}/observe').status_code in (409,503)
    with connect(p) as con: assert con.execute('SELECT count(*) FROM remote_effects').fetchone()[0]==1
    with connect(l) as con: assert con.execute('SELECT count(*) FROM observations').fetchone()[0]==0

@pytest.mark.parametrize('kind',['case','checkpoint'])
def test_KA103_aggregate_owner(env,kind):
    c,l,p=env; own=prepare(c,'own'); other=c.post('/v1/operations/prepare',json={'business_operation_id':'other','payload':{}},headers={'X-Principal':'bob'}).json()['operation_id']
    assert c.get(f'/v1/operations/{other}/knowledge').status_code==404
    if kind=='case':
        identifier=c.post('/v1/cases/open',json={'title':'case','operation_ids':[own]}).json()['case_id']
        with connect(l) as con: con.execute('UPDATE case_operations SET operation_id=? WHERE case_id=?',(other,identifier))
        paths=[f'/v1/cases/{identifier}',f'/v1/cases/{identifier}/certificate']
    else:
        identifier=c.post('/v1/checkpoints',json={'marker':'checkpoint','operation_ids':[own]}).json()['checkpoint_id']
        with connect(l) as con: con.execute('UPDATE checkpoints SET operation_ids_json=? WHERE checkpoint_id=?',(json.dumps([other]),identifier))
        paths=[f'/v1/checkpoints/{identifier}']
    for path in paths:
        r=c.get(path); assert r.status_code in (404,409); assert other not in r.text

@pytest.mark.parametrize('damage',['delete','substitute'])
def test_KA102_membership_loss(env,damage):
    c,l,p=env; a=confirmed(c); b=prepare(c,'second'); other=prepare(c,'third'); assert send(c,other).status_code==200; c.post(f'/v1/operations/{other}/observe')
    cid=c.post('/v1/cases/open',json={'title':'two','operation_ids':[a,b]}).json()['case_id']
    assert c.get(f'/v1/cases/{cid}/certificate').json()['payload']['status']=='UNRESOLVED_UNKNOWN'
    with connect(l) as con:
        if damage=='delete': con.execute('DELETE FROM case_operations WHERE case_id=? AND operation_id=?',(cid,b))
        else: con.execute('UPDATE case_operations SET operation_id=? WHERE case_id=? AND operation_id=?',(other,cid,b))
    assert c.get(f'/v1/cases/{cid}').status_code==409
    assert c.get(f'/v1/cases/{cid}/certificate').status_code==409

@pytest.mark.parametrize('raw',['{','null','"not-an-array"','{"x":1}','[{}]','["x","x"]',json.dumps([str(i) for i in range(101)])])
def test_KA104_checkpoint_shape(env,raw):
    c,l,p=env; op=prepare(c); cid=c.post('/v1/checkpoints',json={'marker':'mark','operation_ids':[op]}).json()['checkpoint_id']
    with connect(l) as con: con.execute('UPDATE checkpoints SET operation_ids_json=? WHERE checkpoint_id=?',(raw,cid))
    r=c.get(f'/v1/checkpoints/{cid}'); assert r.status_code==409; assert r.json()['detail']=='CHECKPOINT_INTEGRITY_FAILURE'

@pytest.mark.parametrize('table,column',[('events','occurred_at'),('attempts','created_at'),('attempts','updated_at'),('decisions','created_at'),('prepared_effects','prepared_at'),('operations','created_at')])
def test_KA105_invalid_timestamps(env,table,column):
    c,l,p=env; op=prepare(c); send(c,op,simulate_timeout_before_provider=True)
    with connect(l) as con: con.execute(f'UPDATE {table} SET {column}=?',('not-a-timestamp',))
    r=c.get(f'/v1/operations/{op}/knowledge')
    assert r.status_code==409 or r.json()['evidence_validity']=='CONTINUITY_UNPROVEN'
    d=evaluate(c,op); assert d.status_code==409 or d.json()['dispatch_authorized'] is False
    assert c.get(f'/v1/operations/{op}/timeline').status_code==409


def test_KA108_schema_errors(env):
    c,l,p=env; spec=c.get('/openapi.json').json()['paths']
    for path,method,codes in [('/v1/operations/{operation_id}/knowledge','get',['404']),('/v1/handoffs/{handoff_id}','get',['404','410']),('/v1/operations/prepare','post',['411','413'])]:
        for code in codes: assert spec[path][method]['responses'][code]['content']['application/json']['schema']['$ref'].endswith('/ErrorResponse')


def test_reconcile_first_invalid_read_dominates(env,monkeypatch):
    c,l,p=env; op=prepare(c); send(c,op,simulate_timeout_before_provider=True)
    original=MockProvider.history_matches; calls=[]
    def injected(self,**kw):
        assert original(self,**kw)
        calls.append(True)
        return len(calls)>1
    monkeypatch.setattr(MockProvider,'history_matches',injected)
    r=c.post(f'/v1/operations/{op}/reconcile'); assert r.status_code==200,r.text
    result=r.json(); assert result['observation']['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert result['recovery']['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert result['recovery']['same_key_evaluation']['dispatch_authorized'] is False
    assert evaluate(c,op).json()['dispatch_authorized'] is True


def test_legacy_or_deleted_membership_witness_never_certifies_completeness(env):
    c,l,p=env; op=confirmed(c)
    cid=c.post('/v1/cases/open',json={'title':'case','operation_ids':[op]}).json()['case_id']
    assert c.get(f'/v1/cases/{cid}/certificate').json()['payload']['status']=='EFFECTS_OBSERVED_IN_SIMULATOR'
    with connect(l) as con: con.execute('DELETE FROM aggregate_witnesses')
    result=c.get(f'/v1/cases/{cid}/certificate').json()['payload']
    assert result['membership_validity']=='ORIGINAL_MEMBERSHIP_UNVERIFIED'
    assert result['status']=='UNRESOLVED_UNKNOWN'


@pytest.mark.parametrize('kind',['wrong-digest','extra-claim','missing-claim'])
def test_claim_damage(env,kind):
    c,l,p=env; op=prepare(c); send(c,op,simulate_timeout_before_provider=True)
    with connect(p) as con:
        if kind=='wrong-digest': con.execute("UPDATE dispatch_claims SET request_digest='bad'")
        elif kind=='missing-claim': con.execute('DELETE FROM dispatch_claims')
        else: con.execute("INSERT INTO dispatch_claims SELECT provider,account,'second-key',correlation_token,request_digest FROM dispatch_claims")
    assert inspect(c,op)['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert send(c,op,'SAME_KEY').status_code==409
    with connect(p) as con: assert con.execute('SELECT count(*) FROM remote_effects').fetchone()[0]==0


@pytest.mark.parametrize('damage',['DELETE FROM signing_material',"UPDATE signing_material SET secret=X'FF'", "UPDATE signing_material SET secret='replaced'"])
def test_signing_material_damage(env,monkeypatch,damage):
    from kiro_aftermath.app import create_app
    from fastapi.testclient import TestClient
    monkeypatch.delenv('AFTERMATH_DEMO_SIGNING_SECRET',raising=False)
    c,l,p=env; op=confirmed(c)
    doc=c.post('/v1/handoffs',json={'operation_id':op}).json()
    with connect(l) as con: con.execute(damage)
    assert c.get(f'/v1/operations/{op}/receipt').status_code==409
    assert c.get('/v1/handoffs/'+doc['payload']['handoff_id']).status_code==409
    assert inspect(c,op)['effect_knowledge']=='EFFECT_CONFIRMED'
    # Missing/corrupt material is not regenerated at restart.
    if 'replaced' not in damage:
        with TestClient(create_app(l,p,'audit-token'),headers={'Authorization':'Bearer audit-token'}) as reopened:
            assert reopened.get(f'/v1/operations/{op}/receipt').status_code==409
        with connect(l) as con:
            row=con.execute('SELECT secret FROM signing_material').fetchone()
            assert row is None if damage.startswith('DELETE') else row[0]==b'\xff'


@pytest.mark.parametrize('sql',["UPDATE events SET event_id=X'FF' WHERE event_type='PREPARED'", "UPDATE operations SET created_at=X'FF'"])
def test_bad_metadata_isolated(env,sql):
    c,l,p=env; op=prepare(c)
    with connect(l) as con: con.execute(sql)
    other=prepare(c,'healthy')
    assert send(c,op).status_code==409
    items=c.get('/v1/operations').json()['operations']
    assert any(x['operation_id']==other and x['evidence_validity']=='CURRENT_LOCAL_CHECK' for x in items)
    assert any(x['operation_id']==op and x['evidence_validity']=='CONTINUITY_UNPROVEN' for x in items)


def test_decision_context_exhaustive_policy():
    """Independent safety implications across all abstract input combinations."""
    from kiro_aftermath.decision import DecisionContext
    count=0
    for provider,state,valid,attempts,prior,claim,mode in product(
            ['MOCK_IDEMPOTENT','MOCK_UNSAFE'], ['UNKNOWN','EFFECT_CONFIRMED','CONFLICTING_EVIDENCE'],
            ['CURRENT_LOCAL_CHECK','CONTINUITY_UNPROVEN'], [(),('MAY_HAVE_BEEN_SENT',),('CHANNEL_TIMEOUT',),('RESPONSE_RECEIVED',),('TRANSPORT_ERROR',)],
            [False,True],[False,True],['INITIAL','SAME_KEY','FRESH_KEY']):
        k={'effect_knowledge':state,'evidence_validity':valid}
        verdict=DecisionContext('test',provider,k,attempts,prior,claim).evaluate(mode)
        expected=(valid=='CURRENT_LOCAL_CHECK' and state=='UNKNOWN' and 'MAY_HAVE_BEEN_SENT' not in attempts and
                  ((mode=='INITIAL' and not attempts and not prior) or
                   (mode=='SAME_KEY' and bool(attempts) and claim and provider=='MOCK_IDEMPOTENT')))
        assert verdict['dispatch_authorized'] is expected, (provider,state,valid,attempts,prior,claim,mode,verdict)
        count+=1
    assert count==720


@pytest.mark.parametrize('provider',['MOCK_UNSAFE','MOCK_IDEMPOTENT'])
@pytest.mark.parametrize('boundary',['claim','before_effect','after_effect'])
def test_abrupt_process_exit_commit_boundaries(env,provider,boundary):
    """Independent process exits without finally/connection cleanup at durable boundaries."""
    import subprocess,sys,os
    c,l,p=env
    op=c.post('/v1/operations/prepare',json={'business_operation_id':'process-boundary','provider':provider,'payload':{}}).json()['operation_id']
    program='''
import os,sys
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app
from kiro_aftermath.providers import MockProvider
ledger,receiver,op,boundary=sys.argv[1:]
app=create_app(ledger,receiver,'audit-token')
if boundary=='claim':
    original=MockProvider.claim_initial
    def terminate(self,**kw):
        assert original(self,**kw)
        os._exit(73)
    MockProvider.claim_initial=terminate
else:
    original=MockProvider.dispatch
    def terminate(self,**kw):
        if boundary=='after_effect':
            original(self,**kw)
        os._exit(73)
    MockProvider.dispatch=terminate
with TestClient(app,headers={'Authorization':'Bearer audit-token'}) as c:
    c.post('/v1/actions/dispatch',json={'operation_id':op,'key_mode':'INITIAL'})
raise RuntimeError('Expected abrupt process termination')
'''
    proc=subprocess.run([sys.executable,'-c',program,l,p,op,boundary],capture_output=True,timeout=20,env={**os.environ,'PYTHONDONTWRITEBYTECODE':'1'})
    assert proc.returncode==73,proc.stderr.decode(errors='replace')
    with connect(p) as con:
        assert con.execute('SELECT count(*) FROM dispatch_claims').fetchone()[0]==1
        assert con.execute('SELECT count(*) FROM remote_effects').fetchone()[0]==int(boundary=='after_effect')
    assert send(c,op).status_code==409
    recovered=c.post(f'/v1/operations/{op}/mark-uncertain').json()
    if boundary=='claim': assert recovered['orphaned_claim_recovered']
    else: assert recovered['reclassified_attempts']==1
    assert inspect(c,op)['effect_knowledge']=='UNKNOWN'
    allowed=provider=='MOCK_IDEMPOTENT'
    assert (send(c,op,'SAME_KEY').status_code==200)==allowed
    with connect(p) as con: assert con.execute('SELECT count(*) FROM remote_effects').fetchone()[0]==int(allowed or boundary=='after_effect')
    observed=c.post(f'/v1/operations/{op}/observe').json()
    assert observed['absence_proven'] is False
    assert observed['effect_knowledge']==('EFFECT_CONFIRMED' if allowed or boundary=='after_effect' else 'UNKNOWN')
    assert send(c,op,'FRESH_KEY').status_code==409


def test_receiver_write_lock_is_not_absence(env,monkeypatch):
    import kiro_aftermath.providers as providers
    c,l,p=env; op=prepare(c); send(c,op,simulate_timeout_before_provider=True)
    original=providers.connect
    def short_wait(*args,**kw):
        con=original(*args,**kw)
        con.execute('PRAGMA busy_timeout=50')
        return con
    monkeypatch.setattr(providers,'connect',short_wait)
    with connect(p) as con:
        con.execute('BEGIN IMMEDIATE')
        r=c.post(f'/v1/operations/{op}/observe')
        assert r.status_code==503 and r.json()['detail']=='RECEIVER_STORAGE_UNAVAILABLE'
    assert inspect(c,op)['absence_proven'] is False
    assert c.post(f'/v1/operations/{op}/observe').status_code==200


def test_KA101_transient_receiver_open_failure(env,monkeypatch):
    import kiro_aftermath.providers as providers
    c,l,p=env; op=prepare(c); send(c,op,simulate_timeout_before_provider=True)
    original=providers.connect; calls=[]
    def interrupted(*a,**kw):
        calls.append(True)
        if len(calls)==1: raise sqlite3.OperationalError('injected transient receiver open failure')
        return original(*a,**kw)
    monkeypatch.setattr(providers,'connect',interrupted)
    result=c.get(f'/v1/operations/{op}/recovery-plan').json()
    assert result['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert result['same_key_evaluation']['verdict']=='REVIEW'
    assert result['same_key_evaluation']['dispatch_authorized'] is False
    assert evaluate(c,op).json()['dispatch_authorized'] is True
