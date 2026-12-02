"""Optional Chromium smoke test: real DOM + FastAPI TestClient via an in-process bridge.

Some sandboxed environments block HTTP navigation. Therefore it
loads the exact HTML/CSS/JS from disk and bridges fetch() calls to the *actual*
FastAPI application in memory. This proves UI logic and API wiring, but does not
prove Kiro's MCP handshake or real network deployment.

Usage: python -m pip install -e '.[test,browser]'
       python -m playwright install chromium
       python scripts/browser_smoke.py
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import tempfile
from pathlib import Path

from fastapi.testclient import TestClient
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from kiro_aftermath.app import create_app

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / 'kiro_aftermath' / 'static'


async def check() -> None:
    try:
        from playwright.async_api import async_playwright
    except ImportError as exc:
        raise SystemExit("Optional dependency missing: install pip -e '.[browser]' and Playwright Chromium") from exc
    html = (STATIC / 'index.html').read_text().replace(
        '<link rel="stylesheet" href="/assets/style.css">', '').replace(
        '<script defer src="/assets/app.js"></script>', '')
    with tempfile.TemporaryDirectory(prefix='kiro-aftermath-browser-') as folder:
        app = create_app(str(Path(folder) / 'ledger.db'), str(Path(folder) / 'mock-provider.db'), 'local-demo-token')
        with TestClient(app) as client:
            async with async_playwright() as pw:
                launch = {'headless': True, 'args': ['--no-sandbox']}
                binary = shutil.which('chromium') or shutil.which('chromium-browser')
                if binary:
                    launch['executable_path'] = binary
                browser = await pw.chromium.launch(**launch)
                try:
                    page = await browser.new_page(viewport={'width': 1440, 'height': 1050})
                    errors: list[str] = []
                    page.on('pageerror', lambda error: errors.append(str(error)))

                    invalidate_after_suffix = None
                    async def api_bridge(path=None, opts=None):
                        nonlocal invalidate_after_suffix
                        if not isinstance(path, str):
                            return {'status': 200, 'data': {}}
                        opts = opts or {}
                        response = client.request(opts.get('method', 'GET'), path,
                            headers=opts.get('headers', {}), content=opts.get('body'))
                        if invalidate_after_suffix and path.endswith(invalidate_after_suffix) and response.status_code==200:
                            invalidate_after_suffix=None
                            from kiro_aftermath.db import connect as db_connect
                            with db_connect(str(Path(folder)/'mock-provider.db')) as db:
                                db.execute('DELETE FROM remote_effects')
                        return {'status': response.status_code, 'data': response.json()}

                    await page.expose_function('__localBackend', api_bridge)
                    await page.set_content(html)
                    await page.add_style_tag(content=(STATIC / 'style.css').read_text())
                    await page.add_script_tag(content='''window.fetch = async (path, opts={}) => {
                      const r = await window.__localBackend(path, opts);
                      return {ok:r.status>=200 && r.status<300,
                              status:r.status, json:async()=>r.data};
                    };''')
                    await page.add_script_tag(content=(STATIC / 'app.js').read_text())
                    await page.locator('#nextStep').click()  # prepare
                    await page.wait_for_function("document.querySelector('#guideSteps li[data-step=\"0\"]').classList.contains('complete')")
                    await page.wait_for_function("document.querySelector('#status').textContent === 'UNKNOWN'")
                    await page.locator('#nextStep').click()  # remote commits + ack lost
                    await page.locator('#ghostCard').wait_for(state='visible')
                    if os.getenv('AFTERMATH_SCREENSHOT_DIR'):
                        await page.screenshot(path=str(Path(os.environ['AFTERMATH_SCREENSHOT_DIR'])/'ghost-operation.png'),full_page=True)
                    await page.locator('#nextStep').click()  # evaluate retry
                    await page.wait_for_function("document.querySelector('#decisionResult').classList.contains('needs-observation') || document.querySelector('#decisionResult').classList.contains('blocked')")
                    decision_text = await page.locator('#decisionResult').inner_text()
                    assert ('Blocked' in decision_text or 'More evidence required' in decision_text), decision_text
                    await page.locator('#nextStep').click()  # observe
                    await page.wait_for_function("document.querySelector('#status').textContent === 'EFFECT_CONFIRMED'")
                    await page.locator('#ghostCard').wait_for(state='hidden')
                    await page.locator('#nextStep').click()  # compare
                    await page.locator('.contrast-card').first.wait_for(state='visible')
                    assert await page.locator('.contrast-card').count() == 3
                    if os.getenv('AFTERMATH_SCREENSHOT_DIR'):
                        await page.screenshot(path=str(Path(os.environ['AFTERMATH_SCREENSHOT_DIR'])/'strategy-comparison.png'),full_page=True)
                    await page.locator('#certificate').click()
                    await page.locator('.receipt-row').first.wait_for(state='visible')
                    assert await page.locator('.receipt-row').count() == 5
                    await page.locator('#impact').click()
                    await page.locator('.graph-node').first.wait_for(state='visible')
                    assert await page.locator('.graph-node').count() == 5
                    await page.locator('#propose').click()
                    await page.locator('.plan-step').first.wait_for(state='visible')
                    assert await page.locator('.plan-step').count() >= 1
                    op_id = await page.locator('#opId').inner_text()
                    await page.locator('#resetScenario').click()
                    await page.locator('summary', has_text='Resume an existing operation').click()
                    await page.locator('#resumeId').fill(op_id)
                    await page.locator('#resume').click()
                    await page.wait_for_function("document.querySelector('#status').textContent === 'EFFECT_CONFIRMED'")
                    assert await page.locator('#opId').inner_text() == op_id
                    assert 'observed count 1' in await page.locator('#providerLane').inner_text()
                    # A successful transport acknowledgement is not a lost response.
                    h={'Authorization':'Bearer local-demo-token'}
                    prepared=client.post('/v1/operations/prepare',headers=h,json={'provider':'MOCK_UNSAFE','business_operation_id':'normal-ack','payload':{'revision':1}}).json()
                    normal=prepared['operation_id']
                    assert client.post('/v1/actions/dispatch',headers=h,json={'operation_id':normal}).json()['dispatch_state']=='RESPONSE_RECEIVED'
                    await page.locator('#resumeId').fill(normal)
                    await page.locator('#resume').click()
                    await page.wait_for_function("document.querySelector('#transportState').textContent === 'RESPONSE RECEIVED'")
                    assert not await page.locator('#ghostCard').is_visible()
                    # Independent audit regressions: real API, no fabricated decisions.
                    from kiro_aftermath.db import connect
                    async def settled():
                        await page.wait_for_function('!state.busy')
                    async def resume_id(op):
                        await page.locator('#resumeId').fill(op)
                        await page.locator('#resume').click(); await settled()
                    def prep(name):
                        r=client.post('/v1/operations/prepare',headers=h,json={'business_operation_id':name,'payload':{}})
                        assert r.status_code==200,r.text
                        return r.json()['operation_id']
                    def send(op,**kwargs):
                        r=client.post('/v1/actions/dispatch',headers=h,json={'operation_id':op,**kwargs})
                        assert r.status_code==200,r.text
                        return r.json()
                    op=prep('stale-preview');send(op,simulate_timeout_after_commit=True)
                    await resume_id(op)
                    await page.locator('#preview').click();await settled()
                    assert await page.locator('#retry').is_enabled()
                    assert client.post(f'/v1/operations/{op}/observe',headers=h).json()['effect_knowledge']=='EFFECT_CONFIRMED'
                    await page.locator('#retry').click();await settled()
                    assert 'EFFECT_ALREADY_CONFIRMED' in await page.locator('#decisionResult').inner_text()
                    assert not await page.locator('#retry').is_enabled()
                    assert await page.locator('#status').inner_text()=='EFFECT_CONFIRMED'
                    assert 'EFFECT_ALREADY_CONFIRMED' in await page.locator('#notice').inner_text()
                    with connect(str(Path(folder)/'mock-provider.db')) as db:
                        count=db.execute('SELECT count(*) FROM remote_effects').fetchone()[0]
                    assert count==3,count  # two earlier operations and this operation
                    await page.locator('#certificate').click();await settled()
                    await page.locator('#propose').click();await settled()
                    assert 'CONTINUE WITH EXISTING EFFECT' in await page.locator('#recoveryPlan').inner_text()
                    assert 'historical snapshot' in await page.locator('#receipt').inner_text()
                    with connect(str(Path(folder)/'mock-provider.db')) as db: db.execute('DELETE FROM remote_effects')
                    await page.locator('#refreshInbox').click();await settled()
                    assert await page.locator('#evidenceValidity').inner_text()=='CONTINUITY UNPROVEN'
                    assert 'CONTINUE WITH EXISTING EFFECT' not in await page.locator('#recoveryPlan').inner_text()
                    assert 'Observed' not in await page.locator('#receipt').inner_text()
                    op=prep('timeout-then-ack');send(op,simulate_timeout_after_commit=True);send(op,key_mode='SAME_KEY')
                    await resume_id(op)
                    assert await page.locator('#transportState').inner_text()=='RESPONSE RECEIVED'
                    assert not await page.locator('#ghostCard').is_visible()
                    assert 'Response received' in await page.locator('#currentSummary').inner_text()
                    assert 'CHANNEL TIMEOUT' in await page.locator('#agentLane').inner_text()
                    op=prep('ack-then-timeout');send(op);send(op,key_mode='SAME_KEY',simulate_timeout_after_commit=True)
                    await resume_id(op)
                    assert await page.locator('#transportState').inner_text()=='CHANNEL TIMEOUT'
                    assert await page.locator('#ghostCard').is_visible()
                    assert 'response was lost' in await page.locator('#currentSummary').inner_text()
                    # Corrupt observation data after a preview: listing stays usable;
                    # failed inspection invalidates all derived cards.
                    await page.locator('#preview').click();await settled()
                    assert await page.locator('#retry').is_enabled()
                    client.post(f'/v1/operations/{op}/observe',headers=h)
                    with connect(str(Path(folder)/'ledger.db')) as db:
                        db.execute("UPDATE events SET details_json='bad' WHERE operation_id=? AND event_type='PROVIDER_OBSERVATION'",(op,))
                    await page.locator('#refreshInbox').click();await settled()
                    assert not await page.locator('#retry').is_enabled()
                    assert 'NOT CHECKED' in await page.locator('#evidenceValidity').inner_text()
                    assert 'LEDGER_EVIDENCE_INTEGRITY_FAILURE' in await page.locator('#notice').inner_text()
                    # Authentication failure and a lost gateway response invalidate previews.
                    op=prep('gateway-errors');send(op,simulate_timeout_after_commit=True)
                    await resume_id(op)
                    await page.locator('#preview').click();await settled()
                    assert await page.locator('#retry').is_enabled()
                    await page.evaluate("document.querySelector('#token').value='invalid-token'")
                    await page.locator('#retry').click();await settled()
                    assert 'DEV_TOKEN_INVALID' in await page.locator('#notice').inner_text()
                    assert not await page.locator('#retry').is_enabled()
                    await page.evaluate("document.querySelector('#token').value='local-demo-token'")
                    await page.locator('#preview').click();await settled()
                    assert await page.locator('#retry').is_enabled()
                    # The backend executes, but the client loses its response. No retry loop.
                    await page.evaluate("""() => {window.savedFetch=window.fetch; window.fetch=async(path,opts)=>{const r=await window.savedFetch(path,opts);if(path==='/v1/actions/dispatch')throw new Error('simulated response loss');return r}}""")
                    await page.locator('#retry').click();await settled()
                    assert 'simulated response loss' in await page.locator('#notice').inner_text()
                    assert not await page.locator('#retry').is_enabled()
                    await page.evaluate('window.fetch=window.savedFetch')
                    assert len(client.get(f'/v1/operations/{op}/timeline',headers=h).json()['attempts'])==2
                    # A real interrupted worker leaves a durable active barrier;
                    # a provider I/O error follows the normal transport-error path.
                    from unittest.mock import patch
                    from kiro_aftermath.providers import MockProvider
                    original_dispatch=MockProvider.dispatch
                    def interrupted(self, **kwargs):
                        original_dispatch(self, **kwargs)
                        raise RuntimeError('injected worker interruption')
                    for transport,summary in [('MAY_HAVE_BEEN_SENT','send may still be active'),('TRANSPORT_ERROR','transport failed')]:
                        op=prep(transport)
                        if transport=='MAY_HAVE_BEEN_SENT':
                            with patch.object(MockProvider,'dispatch',interrupted):
                                try: send(op)
                                except RuntimeError as exc: assert 'injected worker interruption' in str(exc)
                                else: raise AssertionError('Expected interrupted worker')
                        else:
                            with patch.object(MockProvider,'dispatch',side_effect=OSError('injected receiver error')):
                                assert send(op)['dispatch_state']=='TRANSPORT_ERROR'
                        await resume_id(op)
                        assert await page.locator('#transportState').inner_text()==transport.replace('_',' ')
                        assert summary in await page.locator('#currentSummary').inner_text()
                    # KA-009: lose a read, then let a real observation interleave
                    # between preview evaluation and delivery of its response.
                    op=prep('preview-interleaving');send(op,simulate_timeout_after_commit=True)
                    await resume_id(op)
                    await page.evaluate("""() => {window.savedFetch=window.fetch; window.fetch=async(path,opts)=>{if(path.endsWith('/knowledge'))throw new Error('injected failed inspection');return window.savedFetch(path,opts)}}""")
                    await page.locator('#refreshInbox').click();await settled()
                    assert await page.evaluate('state.snapshot===null')
                    await page.evaluate('window.fetch=window.savedFetch')
                    await page.evaluate("""() => {window.savedFetch=window.fetch; window.fetch=async(path,opts)=>{const r=await window.savedFetch(path,opts);if(path==='/v1/actions/evaluate'){const body=JSON.parse(opts.body);const observation=await window.savedFetch('/v1/operations/'+body.operation_id+'/observe',{method:'POST',headers:opts.headers});if(!observation.ok)throw new Error('observation failed')}return r}}""")
                    await page.locator('#preview').click();await settled()
                    await page.evaluate('window.fetch=window.savedFetch')
                    assert await page.locator('#status').inner_text()=='EFFECT_CONFIRMED'
                    assert not await page.locator('#retry').is_enabled()
                    assert 'Admitted' not in await page.locator('#decisionResult').inner_text()
                    # Plan and receipt must also lose positive content when
                    # evidence changes after a failed inspection, before delivery.
                    for button,suffix,card,positive in [('#propose','/recovery-plan','#recoveryPlan','CONTINUE WITH EXISTING EFFECT'),('#certificate','/certificate','#receipt','Observed')]:
                        op=prep('snapshot-null-'+suffix.strip('/'));send(op)
                        assert client.post(f'/v1/operations/{op}/observe',headers=h).json()['effect_knowledge']=='EFFECT_CONFIRMED'
                        await resume_id(op)
                        await page.evaluate("""() => {window.savedFetch=window.fetch; window.fetch=async(path,opts)=>{if(path.endsWith('/knowledge'))throw new Error('injected failed inspection');return window.savedFetch(path,opts)}}""")
                        await page.locator('#refreshInbox').click();await settled()
                        assert await page.evaluate('state.snapshot===null')
                        await page.evaluate('window.fetch=window.savedFetch')
                        invalidate_after_suffix=suffix
                        await page.locator(button).click();await settled()
                        assert invalidate_after_suffix is None
                        assert positive not in await page.locator(card).inner_text()
                        assert not await page.locator('#retry').is_enabled()
                    await page.locator('#resetScenario').click()
                    await page.locator('#payload').fill('{"a":1,"a":2}')
                    await page.locator('#nextStep').click();await settled()
                    assert 'INVALID_JSON' in await page.locator('#notice').inner_text()
                    assert not errors, errors
                    print('PASS: real Chromium DOM + FastAPI in-process bridge, 5 steps, ghost, decision, proof, graph, comparison and read-only resume; stale admission, stale plan/receipt, transport history, corrupt inspection and snapshot-null interleaving regressions')
                finally:
                    await browser.close()


if __name__ == '__main__':
    asyncio.run(check())
