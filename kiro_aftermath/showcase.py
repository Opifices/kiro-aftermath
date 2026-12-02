"""Public judge showcase. Only fixed, ephemeral simulations; no raw gateway.

Each request creates a fresh ledger/receiver pair in a private temp directory.
The real recovery API is driven in process; no user credentials or external I/O.
Only this app may be bound to a public interface. Apply hosting rate limits.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import BoundedSemaphore
from typing import Literal
from uuid import uuid4
import os
import sqlite3

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.testclient import TestClient
from .app import create_app
from .db import connect

STATIC = Path(__file__).parent / 'static'
slots = BoundedSemaphore(2)
app = FastAPI(title='Kiro Aftermath public showcase', version='1.1.0rc1', docs_url=None, redoc_url=None, openapi_url=None)
app.mount('/assets', StaticFiles(directory=STATIC), name='assets')

@app.get('/', include_in_schema=False)
def home():
    return FileResponse(STATIC/'showcase.html')

@app.get('/healthz')
def health():
    return {'status':'ok','scope':'PUBLIC_FIXED_SIMULATION_ONLY'}


def run_scenario(kind: str) -> dict:
    with TemporaryDirectory(prefix='aftermath-showcase-') as tmp:
        folder = Path(tmp)
        ledger, receiver = folder/'ledger.db', folder/'receiver.db'
        provider = 'MOCK_IDEMPOTENT' if kind in {'idempotent','rollback'} else 'MOCK_UNSAFE'
        secret = uuid4().hex
        service = create_app(str(ledger),str(receiver),secret)
        with TestClient(service, headers={'Authorization': 'Bearer '+secret}) as client:
            def call(method, path, body=None, expected=200):
                result = client.request(method,path,json=body)
                if result.status_code != expected:
                    raise RuntimeError(f'Scenario assertion: {path} returned {result.status_code}')
                return result.json()
            prepared = call('POST','/v1/operations/prepare',{'provider':provider,'business_operation_id':'judge-demo','payload':{'service':'checkout','revision':42}})
            op = prepared['operation_id']
            action = {'operation_id':op,'key_mode':'INITIAL'}
            sent = call('POST','/v1/actions/dispatch',{**action,'simulate_timeout_after_commit':True})
            unknown = call('GET',f'/v1/operations/{op}/knowledge')
            evaluation = call('POST','/v1/actions/evaluate',{**action,'key_mode':'SAME_KEY'})
            retry = call('POST','/v1/actions/dispatch',{**action,'key_mode':'SAME_KEY'},expected=200 if provider=='MOCK_IDEMPOTENT' else 409)
            observed = call('POST',f'/v1/operations/{op}/observe')
            plan = call('GET',f'/v1/operations/{op}/recovery-plan')
            contrast = call('POST','/v1/demo/contrast')
            stages = [
                {'title':'Prepare a stable business identity','status':'PREPARED','detail':'No receiver mutation yet.', 'evidence':prepared},
                {'title':'Receiver commits; acknowledgement disappears','status':unknown['effect_knowledge'],'detail':sent['dispatch_state'], 'evidence':sent},
                {'title':'Evaluate and request the same-key retry','status':evaluation['verdict'],'detail':evaluation['reason_code'],'evidence':{'evaluation':evaluation,'retry_response':retry}},
                {'title':'Observe the receiver independently','status':observed['effect_knowledge'],'detail':f"{observed['observed_count']} effect(s) observed in the simulator",'evidence':observed},
                {'title':'Propose the next action','status':'PROPOSAL_ONLY','detail':' / '.join(plan['proposal']),'evidence':plan},
            ]
            if kind=='rollback':
                # Simulate known receiver history loss after observing an effect.
                with connect(str(receiver)) as con:
                    con.execute('DELETE FROM remote_effects')
                invalid = call('GET',f'/v1/operations/{op}/knowledge')
                refusal = call('POST','/v1/actions/dispatch',{**action,'key_mode':'SAME_KEY'},expected=409)
                assert invalid['evidence_validity']=='CONTINUITY_UNPROVEN'
                stages.append({'title':'Receiver history disappears','status':invalid['evidence_validity'],'detail':'Historical confirmation is not current proof. Dispatch refused.','evidence':{'knowledge':invalid,'refusal':refusal}})
            timeline = call('GET',f'/v1/operations/{op}/timeline')
            # Never export signing tokens, host paths or internal exception text.
            return {'scope':'EPHEMERAL_SIMULATOR_ONLY','scenario':kind,'provider':provider,'stages':stages,'comparisons':contrast['comparisons'],'timeline':timeline}

@app.post('/api/run/{kind}')
def run(kind: Literal['unsafe','idempotent','rollback']):
    if not slots.acquire(blocking=False):
        raise HTTPException(503,'Showcase busy; try again.')
    try:
        return run_scenario(kind)
    finally:
        slots.release()


def main():
    import uvicorn
    uvicorn.run('kiro_aftermath.showcase:app', host=os.getenv('SHOWCASE_BIND','127.0.0.1'),port=int(os.getenv('PORT','8080')),limit_concurrency=20)
