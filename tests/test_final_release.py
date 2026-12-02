"""Fault-injection regressions against the final executable runtime."""
import json
import sqlite3
import hmac
import pytest
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app
from kiro_aftermath.db import connect
from kiro_aftermath.showcase import app as showcase, run_scenario
from kiro_aftermath.core import canonical_bytes
from test_v07_recovery import prepare, dispatch, observe, open_client, BODY, HEADERS


def knowledge(c, op):
    return c.get(f'/v1/operations/{op}/knowledge').json()


def plan(c, op):
    return c.get(f'/v1/operations/{op}/recovery-plan').json()['proposal']


def backup(source, target):
    with sqlite3.connect(source) as a, sqlite3.connect(target) as b:
        a.backup(b)


def test_receiver_rollback_reused_revision(tmp_path):
    ledger, remote, snap = [tmp_path / x for x in ('ledger','remote','snap')]
    with open_client(ledger, remote) as c:
        op = prepare(c)['operation_id']
        dispatch(c, op, simulate_timeout_before_provider=True)
        backup(remote, snap)
        # Create a receiver effect using the exact existing identity after the snapshot.
        from kiro_aftermath.providers import MockProvider
        p = prepare(c)
        with connect(str(remote)) as con:
            con.execute('INSERT INTO remote_effects VALUES(?,?,?,?,?,?)', ('MOCK_UNSAFE','mock-account',p['external_key'],p['correlation_token'],'first',p['request_digest']))
        before = observe(c, op)
        assert before['effect_knowledge'] == 'EFFECT_CONFIRMED'
        backup(snap, remote)
        assert knowledge(c, op)['evidence_validity'] == 'CONTINUITY_UNPROVEN'
        after = observe(c, op)
        assert after['effect_knowledge'] == 'CONFLICTING_EVIDENCE'
        assert 'CONTINUE_WITH_EXISTING_EFFECT' not in plan(c, op)
        assert dispatch(c,op,key_mode='SAME_KEY').status_code == 409


@pytest.mark.parametrize('provider,allowed',[('MOCK_IDEMPOTENT',True),('MOCK_UNSAFE',False)])
def test_orphaned_claim_recovery(tmp_path,provider,allowed):
    ledger,remote = tmp_path/'ledger',tmp_path/'receiver'
    with TestClient(create_app(str(ledger),str(remote),'test-secret'),headers=HEADERS,raise_server_exceptions=False) as c:
        op=prepare(c,{**BODY,'provider':provider})['operation_id']
        with connect(str(ledger)) as db:
            db.execute("CREATE TRIGGER fail_attempt BEFORE INSERT ON attempts BEGIN SELECT RAISE(ABORT,'injected failure'); END")
        assert dispatch(c,op).status_code==500
        with connect(str(ledger)) as db:
            db.execute('DROP TRIGGER fail_attempt')
        assert dispatch(c,op).status_code==409
        assert 'RECOVER_ORPHANED_DISPATCH_CLAIM' in plan(c,op)
        r=c.post(f'/v1/operations/{op}/mark-uncertain').json()
        assert r['orphaned_claim_recovered'] and not r['absence_proven']
        assert (dispatch(c,op,key_mode='SAME_KEY').status_code==200)==allowed
        with connect(str(remote)) as db:
            assert db.execute('SELECT COUNT(*) FROM remote_effects').fetchone()[0]==int(allowed)


def test_historical_certificate_invalid_after_epoch_loss(client,tmp_path):
    op=prepare(client)['operation_id'];dispatch(client,op);observe(client,op)
    cid=client.post('/v1/cases/open',json={'title':'case','operation_ids':[op]}).json()['case_id']
    with connect(str(tmp_path/'provider.db')) as db: db.execute("UPDATE lineage SET epoch='other'")
    k=knowledge(client,op)
    assert k['historical_knowledge']=='EFFECT_CONFIRMED' and k['effect_knowledge']=='UNKNOWN'
    assert client.get(f'/v1/cases/{cid}/certificate').json()['payload']['status']=='UNRESOLVED_UNKNOWN'
    assert 'CONTINUE_WITH_EXISTING_EFFECT' not in plan(client,op)


def test_wrong_key_same_digest_conflict(client,tmp_path):
    p=prepare(client);op=p['operation_id']
    with connect(str(tmp_path/'provider.db')) as db:
        db.execute('INSERT INTO remote_effects VALUES(?,?,?,?,?,?)',('MOCK_UNSAFE','mock-account','wrong',p['correlation_token'],'wrong-effect',p['request_digest']))
    assert observe(client,op)['effect_knowledge']=='CONFLICTING_EVIDENCE'


def test_same_count_different_effect_invalidates_history(client,tmp_path):
    op=prepare(client)['operation_id'];dispatch(client,op);observe(client,op)
    with connect(str(tmp_path/'provider.db')) as db: db.execute("UPDATE remote_effects SET effect_id='replacement'")
    assert knowledge(client,op)['evidence_validity']=='CONTINUITY_UNPROVEN'
    assert observe(client,op)['effect_knowledge']=='CONFLICTING_EVIDENCE'


def test_evidence_tampering_blocks(client,tmp_path):
    op=prepare(client)['operation_id'];dispatch(client,op);observe(client,op)
    with connect(str(tmp_path/'ledger.db')) as db:
        db.execute("UPDATE observations SET evidence_json='{}'")
    assert knowledge(client,op)['effect_knowledge']=='CONFLICTING_EVIDENCE'
    assert dispatch(client,op,key_mode='SAME_KEY').status_code==409


def test_nonascii_auth_and_unsafe_integer(client):
    r=client.get('/v1/operations',headers={'Authorization':b'Bearer \xff'})
    assert r.status_code==401
    assert client.post('/v1/operations/prepare',json={**BODY,'payload':{'x':2**53}}).status_code==422
    with pytest.raises(ValueError): canonical_bytes({'x':2**53})


def test_contract_is_bound_and_tamper_fails(client,tmp_path):
    op=prepare(client)['operation_id']
    with connect(str(tmp_path/'ledger.db')) as db: db.execute("UPDATE operation_contracts SET contract_digest='wrong'")
    assert dispatch(client,op).status_code==409


def test_inbox_and_denial_log(client):
    op=prepare(client)['operation_id'];dispatch(client,op,simulate_timeout_after_commit=True)
    assert dispatch(client,op,key_mode='SAME_KEY').status_code==409
    assert client.get('/v1/operations').json()['operations'][0]['operation_id']==op
    assert not client.get('/v1/operations',headers={'X-Principal':'bob'}).json()['operations']
    assert any(d['verdict']!='ADMIT' for d in client.get(f'/v1/operations/{op}/timeline').json()['decisions'])


@pytest.mark.parametrize('kind',['unsafe','idempotent','rollback'])
def test_public_scenarios(kind):
    r=run_scenario(kind)
    assert r['scope']=='EPHEMERAL_SIMULATOR_ONLY'
    assert len(r['stages'])>=5 and len(r['comparisons'])==3
    assert r['stages'][3]['status']=='EFFECT_CONFIRMED'
    if kind=='rollback': assert r['stages'][-1]['status']=='CONTINUITY_UNPROVEN'


def test_public_showcase_exposes_no_raw_gateway():
    with TestClient(showcase) as c:
        assert c.get('/').status_code==200
        assert c.post('/v1/actions/dispatch',json={}).status_code==404
        assert c.get('/v1/operations').status_code==404
        assert c.post('/api/run/custom',json={}).status_code==422


def test_signing_key_separate_and_persistent(tmp_path,monkeypatch):
    monkeypatch.delenv('AFTERMATH_DEMO_SIGNING_SECRET',raising=False)
    l,r=tmp_path/'ledger',tmp_path/'receiver'
    with open_client(l,r) as c:
        op=prepare(c)['operation_id'];doc=c.post('/v1/handoffs',json={'operation_id':op}).json()
        assert doc['authenticator']!=hmac.new(b'test-secret',doc['digest'].encode(),'sha256').hexdigest()
    with open_client(l,r,'rotated') as c:
        assert c.get('/v1/handoffs/'+doc['payload']['handoff_id']).status_code==200
