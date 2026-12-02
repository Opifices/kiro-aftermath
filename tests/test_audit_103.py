"""Independent v1.0.2 re-audit regressions, against temporary mock stores only."""
import importlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event

import pytest
from fastapi.testclient import TestClient
from kiro_aftermath import db as storage
from kiro_aftermath.app import create_app
from kiro_aftermath.db import connect
from kiro_aftermath.providers import MockProvider, ProviderConflict
from test_audit_102 import env, prepare, confirmed


def send(c, op, mode='INITIAL', **extra):
    return c.post('/v1/actions/dispatch', json={'operation_id':op, 'key_mode':mode, **extra})


def inspect(c, op):
    return c.get(f'/v1/operations/{op}/knowledge').json()


def evaluate(c, op, mode='SAME_KEY'):
    return c.post('/v1/actions/evaluate', json={'operation_id':op, 'key_mode':mode})


@pytest.mark.parametrize('damage', [
    "DELETE FROM attempts WHERE rowid=(SELECT MIN(rowid) FROM attempts)",
    "DELETE FROM events WHERE event_type='MAY_HAVE_BEEN_SENT' AND rowid=(SELECT MIN(rowid) FROM events WHERE event_type='MAY_HAVE_BEEN_SENT')",
    "DELETE FROM events WHERE event_type='PREPARED'",
    "DELETE FROM events WHERE event_type='CHANNEL_TIMEOUT' AND rowid=(SELECT MIN(rowid) FROM events WHERE event_type='CHANNEL_TIMEOUT')",
    "DELETE FROM decisions WHERE verdict='ADMIT' AND action='INITIAL'",
    "UPDATE decisions SET action_digest='sha256:wrong' WHERE action='INITIAL'",
    "UPDATE attempts SET state='MAY_HAVE_BEEN_SENT' WHERE rowid=(SELECT MIN(rowid) FROM attempts)",
    "DELETE FROM decisions WHERE verdict='BLOCK'",
    "DELETE FROM events WHERE event_type='DISPATCH_DENIED'",
])
def test_KA001_operational_witness_loss(env, damage):
    c,l,p=env; op=prepare(c)
    assert send(c,op,simulate_timeout_before_provider=True).status_code==200
    assert send(c,op,'SAME_KEY',simulate_timeout_before_provider=True).status_code==200
    assert send(c,op,'FRESH_KEY').status_code==409
    with connect(l) as con: con.execute(damage)
    healthy=prepare(c,'healthy')
    k=inspect(c,op)
    assert k['evidence_validity']=='CONTINUITY_UNPROVEN',k
    assert evaluate(c,op).json()['dispatch_authorized'] is False
    assert send(c,op,'SAME_KEY').status_code==409
    assert c.post(f'/v1/operations/{op}/mark-uncertain').status_code==409
    assert c.get(f'/v1/operations/{op}/timeline').status_code==409
    with connect(p) as con: assert con.execute('SELECT count(*) FROM remote_effects').fetchone()[0]==0
    items={x['operation_id']:x for x in c.get('/v1/operations').json()['operations']}
    assert items[op]['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert items[healthy]['evidence_validity']=='CURRENT_LOCAL_CHECK'
    assert c.get(f'/v1/operations/{op}/receipt').json()['receipt']['knowledge']['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert 'CONTINUE_WITH_EXISTING_EFFECT' not in c.get(f'/v1/operations/{op}/recovery-plan').json()['proposal']


def test_KA001_recovered_claim_lost_attempt(env):
    c,l,p=env; op=prepare(c)
    with connect(l) as con: con.execute("CREATE TRIGGER fail_attempt BEFORE INSERT ON attempts BEGIN SELECT RAISE(ABORT,'injected failure'); END")
    assert send(c,op).status_code==500
    with connect(l) as con: con.execute('DROP TRIGGER fail_attempt')
    assert c.post(f'/v1/operations/{op}/mark-uncertain').json()['orphaned_claim_recovered']
    assert evaluate(c,op).json()['dispatch_authorized'] is True
    with connect(l) as con: con.execute('DELETE FROM attempts')
    assert inspect(c,op)['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert c.post(f'/v1/operations/{op}/mark-uncertain').status_code==409
    assert send(c,op,'SAME_KEY').status_code==409


def test_KA002_missing_individual_receiver_revision(env):
    c,l,p=env; op=confirmed(c)
    assert c.post(f'/v1/operations/{op}/observe').status_code==200
    with connect(p) as con: con.execute('DELETE FROM observation_sequence WHERE revision=1')
    k=inspect(c,op)
    assert k['historical_knowledge']=='EFFECT_CONFIRMED' and k['evidence_validity']=='CONTINUITY_UNPROVEN',k
    assert send(c,op,'SAME_KEY').status_code==409


def test_KA003_late_conflict_preserves_recovery(env,monkeypatch):
    c,l,p=env; op=prepare(c)
    entered,release=Event(),Event()
    def interrupted(self, **kw):
        entered.set()
        assert release.wait(5)
        raise ProviderConflict('RECEIVER_CONTINUITY_UNPROVEN')
    monkeypatch.setattr(MockProvider,'dispatch',interrupted)
    with ThreadPoolExecutor(max_workers=1) as pool:
        future=pool.submit(send,c,op)
        try:
            assert entered.wait(5)
            assert c.post(f'/v1/operations/{op}/mark-uncertain').json()['reclassified_attempts']==1
        finally: release.set()
        assert future.result(timeout=5).status_code==409
    t=c.get(f'/v1/operations/{op}/timeline').json()
    assert t['attempts'][-1]['state']=='CHANNEL_TIMEOUT'
    late=[x for x in t['events'] if x['event_type']=='LATE_TRANSPORT_OUTCOME']
    assert len(late)==1 and late[0]['details']['transport_outcome']=='TRANSPORT_ERROR'
    assert inspect(c,op)['evidence_validity']=='CURRENT_LOCAL_CHECK'


def test_KA004_missing_receiver_never_recreated(env):
    c,l,p=env; op=prepare(c); Path(p).unlink()
    assert inspect(c,op)['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert not Path(p).exists()
    r=c.post(f'/v1/operations/{op}/observe')
    assert r.status_code in (409,503),r.text
    assert not Path(p).exists()
    assert send(c,op).status_code==409
    assert not Path(p).exists()


def test_KA004_missing_ledger_never_recreated(env):
    c,l,p=env; op=prepare(c); Path(l).unlink()
    r=c.get(f'/v1/operations/{op}/knowledge')
    assert r.status_code==503,r.text
    assert not Path(l).exists()


def test_KA005_legacy_extra_binding(tmp_path,monkeypatch):
    # Recreate the legacy v100 schema as written before v1.0.3. No constraint
    # is disabled, and the extra binding is legal in that original schema.
    legacy=storage.SCHEMA.replace('external_key TEXT NOT NULL,\n    request_digest','external_key TEXT,\n    request_digest').replace('    UNIQUE (tenant,operation_id),\n','')
    l,p=map(str,(tmp_path/'ledger.db',tmp_path/'receiver.db'))
    with monkeypatch.context() as m:
        m.setattr(storage,'SCHEMA',legacy)
        app=create_app(l,p,'audit-token')
    with TestClient(app,headers={'Authorization':'Bearer audit-token'},raise_server_exceptions=False) as c:
        op=prepare(c); healthy=prepare(c,'healthy')
        with connect(l) as con:
            con.execute("INSERT INTO idempotency_bindings SELECT tenant,'zz-extra',operation_id,provider,account,NULL,request_digest FROM idempotency_bindings WHERE operation_id=?",(op,))
        assert c.get(f'/v1/operations/{op}/knowledge').status_code==409
        assert evaluate(c,op,'INITIAL').status_code==409
        assert c.post('/v1/operations/prepare',json={'business_operation_id':'audit','payload':{}}).status_code==409
        assert send(c,op).status_code==409
        items={x['operation_id']:x for x in c.get('/v1/operations').json()['operations']}
        assert items[op]['evidence_validity']=='CONTINUITY_UNPROVEN' and items[healthy]['evidence_validity']=='CURRENT_LOCAL_CHECK'
        with connect(p) as con: assert con.execute('SELECT count(*) FROM remote_effects').fetchone()[0]==0


def test_KA005_new_binding_constraints(env):
    import sqlite3
    c,l,p=env; op=prepare(c)
    with connect(l) as con:
        for key in ('NULL',"'extra-key'"):
            with pytest.raises(sqlite3.IntegrityError):
                con.execute(f"INSERT INTO idempotency_bindings SELECT tenant,'zz-extra',operation_id,provider,account,{key},request_digest FROM idempotency_bindings WHERE operation_id=?",(op,))


@pytest.mark.parametrize('damage',['digest','issued_at','surrogate','nonhex','duplicate','null','bad_json'])
def test_KA006_007_handoff_damage(env,damage):
    c,l,p=env; op=prepare(c)
    signed=c.post('/v1/handoffs',json={'operation_id':op}).json(); hid=signed['payload']['handoff_id']
    assert c.get('/v1/handoffs/'+hid).status_code==200
    with connect(l) as con:
        if damage=='digest': con.execute("UPDATE handoffs SET evidence_digest='corrupt'")
        elif damage=='issued_at': con.execute("UPDATE handoffs SET created_at='corrupt'")
        else:
            raw=json.dumps(signed)
            if damage=='surrogate': signed['authenticator']='\ud800'; raw=json.dumps(signed)
            elif damage=='nonhex': signed['authenticator']='z'*64; raw=json.dumps(signed)
            elif damage=='duplicate': raw=raw[:-1]+',"authenticator":'+json.dumps(signed['authenticator'])+'}'
            elif damage=='null': raw='null'
            elif damage=='bad_json': raw='bad'
            con.execute('UPDATE handoffs SET payload_json=?',(raw,))
    r=c.get('/v1/handoffs/'+hid)
    assert r.status_code==409 and r.json()['detail']=='HANDOFF_INTEGRITY_FAILURE',r.text


@pytest.mark.parametrize('second_stamp',['2026-01-01T00:00:00+00:00','2026-01-02T00:00:00+00:00'])
def test_KA008_attempt_order_ignores_wall_clock(env,monkeypatch,second_stamp):
    c,l,p=env; op=prepare(c)
    app_module=importlib.import_module('kiro_aftermath.app')
    from uuid import UUID
    from itertools import count
    descending = count(10000,-1)
    monkeypatch.setattr(app_module,'uuid4',lambda:UUID(int=next(descending)))
    monkeypatch.setattr(app_module,'now_iso',lambda:'2026-01-02T00:00:00+00:00')
    first=send(c,op,simulate_timeout_after_commit=True).json()
    monkeypatch.setattr(app_module,'now_iso',lambda:second_stamp)
    second=send(c,op,'SAME_KEY').json()
    assert second['dispatch_state']=='RESPONSE_RECEIVED'
    t=c.get(f'/v1/operations/{op}/timeline').json()
    assert [a['attempt_id'] for a in t['attempts']]==[first['attempt_id'],second['attempt_id']]
    assert t['attempts'][-1]['state']=='RESPONSE_RECEIVED'
    assert c.get('/v1/operations').json()['operations'][0]['transport_state']=='RESPONSE_RECEIVED'


@pytest.mark.parametrize('damage',['effects','epoch'])
def test_KA010_plan_does_not_ignore_its_own_invalidation(env,monkeypatch,damage):
    c,l,p=env; op=confirmed(c)
    original=MockProvider.history_matches; calls=[]
    def interleaved(self, **kw):
        valid=original(self,**kw); calls.append(valid)
        if len(calls)==1:
            with connect(p) as con:
                con.execute('DELETE FROM remote_effects' if damage=='effects' else "UPDATE lineage SET epoch='other'")
        return valid
    monkeypatch.setattr(MockProvider,'history_matches',interleaved)
    plan=c.get(f'/v1/operations/{op}/recovery-plan').json()
    assert calls and calls[0]
    assert 'CONTINUE_WITH_EXISTING_EFFECT' not in plan['proposal'],plan
    assert plan['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert plan['same_key_evaluation']['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert plan['same_key_evaluation']['dispatch_authorized'] is False
