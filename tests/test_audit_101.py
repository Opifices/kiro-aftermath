"""Regressions for the eight findings in the independent v1.0 report."""
import hashlib
import hmac
import json
import sqlite3
import sys
import types

import httpx
import pytest
from fastapi.testclient import TestClient
from kiro_aftermath.app import create_app
from kiro_aftermath.core import canonical_bytes, derive_binding_id, derive_correlation_id, digest
from kiro_aftermath.db import connect, probe_lineage_pair
from kiro_aftermath.providers import MockProvider
from kiro_aftermath import mcp_bridge
from test_v07_recovery import BODY, prepare, dispatch, observe


def test_health_never_scans_operation_evidence(client, monkeypatch):
    for i in range(5):
        r = client.post('/v1/operations/prepare', json={**BODY, 'business_operation_id': str(i)}, headers={'X-Tenant': f'tenant-{i}'})
        assert r.status_code == 200
    sql = []
    original = sqlite3.connect
    def traced(*a, **kw):
        c = original(*a, **kw)
        c.set_trace_callback(sql.append)
        return c
    monkeypatch.setattr(sqlite3, 'connect', traced)
    def fail(*a, **kw):
        pytest.fail('Health must not project per-operation evidence')
    monkeypatch.setattr(MockProvider, 'history_matches', fail)
    r = client.get('/healthz', headers={'Authorization': 'invalid'})
    assert r.status_code == 200
    assert r.json()['paired_lineage_matches'] is True
    assert r.json()['operation_evidence_checked'] is False
    assert r.json()['scope'] == 'LINEAGE_PAIR_ONLY'
    assert len(sql) == 2 and all('FROM lineage' in q for q in sql), sql


def test_health_missing_provider_does_not_create_it(client, tmp_path):
    missing = tmp_path / 'missing.db'
    assert not probe_lineage_pair(str(tmp_path/'ledger.db'), str(missing), 'unknown')
    assert not missing.exists()


def test_shallow_health_does_not_authorize_invalid_evidence(client, tmp_path):
    op = prepare(client)['operation_id']
    dispatch(client, op); observe(client, op)
    with connect(str(tmp_path/'provider.db')) as db:
        db.execute('DELETE FROM remote_effects')
    assert client.get('/healthz').json()['paired_lineage_matches'] is True
    assert client.get(f'/v1/operations/{op}/knowledge').json()['evidence_validity'] == 'CONTINUITY_UNPROVEN'
    assert dispatch(client, op, key_mode='SAME_KEY').status_code == 409


def test_public_identity_preserves_v10_binding_algorithm(client, tmp_path):
    p = prepare(client)
    with connect(str(tmp_path/'ledger.db')) as con:
        namespace = con.execute('SELECT epoch FROM lineage').fetchone()[0]
    args = ('tenant-A','MOCK_UNSAFE','mock-account','effect.create',BODY['business_operation_id'])
    expected = hmac.new(namespace.encode(),canonical_bytes(list(args)),hashlib.sha256).hexdigest()
    assert derive_binding_id(namespace,*args) == expected == p['external_key']
    assert derive_correlation_id(namespace,expected) == p['correlation_token']
    assert p['correlation_token'] == 'ka-'+hmac.new(namespace.encode(),('correlation:v1:'+expected).encode(),'sha256').hexdigest()


def test_conflict_precedes_concurrent_attempt(client, tmp_path, monkeypatch):
    from conftest import interrupted_dispatch
    op = prepare(client)['operation_id']; interrupted_dispatch(client, op, monkeypatch); observe(client,op)
    # Model two incompatible observations acquired at the same receiver revision:
    # zero followed by a positive observation, with intact event digests.
    with connect(str(tmp_path/'ledger.db')) as db:
        row = db.execute('SELECT * FROM observations').fetchone()
        positive = json.loads(row['evidence_json']); positive['observation_id']='z-positive'
        db.execute('UPDATE observations SET observation_id=?,evidence_json=? WHERE observation_id=?',('z-positive',json.dumps(positive),row['observation_id']))
        db.execute("UPDATE events SET details_json=?,evidence_digest=? WHERE event_type='PROVIDER_OBSERVATION'",(json.dumps(positive),digest(positive)))
        ev = dict(positive,observation_id='a-zero',observed_count=0,effect_ids=[],effects=[])
        db.execute('INSERT INTO observations VALUES(?,?,?,?,?,?,?,?,?)',(row['tenant'],'a-zero',op,'UNKNOWN',0,row['source'],row['observed_at'],row['provider_revision'],json.dumps(ev)))
        db.execute('INSERT INTO events VALUES(?,?,?,?,?,?,?)',(row['tenant'],'audit-zero',op,'PROVIDER_OBSERVATION',digest(ev),row['observed_at'],json.dumps(ev)))
    k = client.get(f'/v1/operations/{op}/knowledge').json()
    assert k['effect_knowledge']=='CONFLICTING_EVIDENCE' and k['evidence_validity']=='CURRENT_LOCAL_CHECK', k
    d=client.post('/v1/actions/evaluate',json={'operation_id':op,'key_mode':'SAME_KEY'}).json()
    assert d['reason_code']=='CONFLICTING_EVIDENCE' and not d['dispatch_authorized']


def test_schema_does_not_advertise_unused_graphs_or_digest_variants(client,tmp_path):
    with connect(str(tmp_path/'ledger.db')) as db:
        assert not db.execute("SELECT name FROM sqlite_master WHERE name IN ('graph_nodes','graph_edges')").fetchall()
        unique = [tuple(x['name'] for x in db.execute(f"PRAGMA index_info('{r['name']}')")) for r in db.execute('PRAGMA index_list(prepared_effects)') if r['unique']]
        assert ('tenant','principal','business_operation_id') in unique
        assert ('tenant','principal','business_operation_id','request_digest') not in unique
    prepare(client)
    assert client.post('/v1/operations/prepare',json={**BODY,'payload':{'changed':True}}).status_code==409


def test_chunked_request_explained(client):
    r=client.post('/v1/operations/prepare', content=iter([b'{}']))
    assert r.status_code==411 and 'chunked' in r.json()['detail']
    assert client.post('/v1/operations/prepare',json=BODY).status_code==200


@pytest.fixture
def fake_mcp(monkeypatch):
    registered={}
    class FastMCP:
        def __init__(self,*args): pass
        def tool(self,*,name):
            def register(fn): registered[name]=fn; return fn
            return register
        def run(self,**kw): pass
    for name in ('mcp','mcp.server','mcp.server.fastmcp'):
        module=types.ModuleType(name); monkeypatch.setitem(sys.modules,name,module)
    sys.modules['mcp.server.fastmcp'].FastMCP=FastMCP
    for key in ('AFTERMATH_TENANT','AFTERMATH_PRINCIPAL','AFTERMATH_DEV_SECRET','AFTERMATH_API_URL'):
        monkeypatch.delenv(key,raising=False)
    return registered


@pytest.mark.parametrize('name,value',[('AFTERMATH_TENANT','bad\nheader'),('AFTERMATH_PRINCIPAL','é'),('AFTERMATH_DEV_SECRET','bad\rsecret'),('AFTERMATH_TENANT','x'*121)])
def test_invalid_bridge_headers_never_send(fake_mcp,monkeypatch,name,value):
    monkeypatch.setenv(name,value)
    def fail(*a,**kw): pytest.fail('Invalid configuration sent a request')
    monkeypatch.setattr(httpx.Client,'request',fail)
    mcp_bridge.main()
    r=fake_mcp['aftermath_request_dispatch']('test')
    assert r['error_type']=='GATEWAY_CONFIGURATION_INVALID' and not r['dispatch_authorized']


@pytest.mark.parametrize('body',[b'',b'[]',b'null',b'"text"'])
def test_invalid_gateway_response_is_uncertain(fake_mcp,monkeypatch,body):
    monkeypatch.setattr(httpx.Client,'request',lambda *a,**kw:httpx.Response(200,content=body))
    mcp_bridge.main()
    r=fake_mcp['aftermath_request_dispatch']('test')
    assert r['error_type']=='GATEWAY_RESPONSE_UNCERTAIN' and r['operation_id']=='test' and not r['dispatch_authorized']


def test_connection_owns_one_scope(tmp_path):
    with connect(str(tmp_path/'single.db'), create=True) as con:
        assert con.execute('SELECT 1').fetchone()[0]==1
    with pytest.raises(sqlite3.ProgrammingError): con.execute('SELECT 1')
