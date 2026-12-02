"""Optional socket HTTP / browser check; real Uvicorn, temporary local stores only."""
import os, shutil, socket, subprocess, sys, tempfile, time
from pathlib import Path
import httpx


def main():
    with tempfile.TemporaryDirectory(prefix='aftermath-http-') as tmp:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
        env = {**os.environ, 'AFTERMATH_DB': str(Path(tmp)/'ledger.db'),
               'AFTERMATH_MOCK_DB': str(Path(tmp)/'receiver.db'), 'AFTERMATH_PORT': str(port),
               'AFTERMATH_DEV_SECRET': 'local-demo-token', 'AFTERMATH_BIND': '127.0.0.1'}
        url = f'http://127.0.0.1:{port}'
        with open(Path(tmp)/'gateway.log','w+') as log:
            proc = subprocess.Popen([sys.executable,'-m','kiro_aftermath.cli'], env=env, stdout=log, stderr=log)
            try:
                with httpx.Client(base_url=url, trust_env=False, timeout=1) as client:
                    for _ in range(60):
                        try:
                            r=client.get('/healthz')
                            if r.status_code==200 and r.json()['paired_lineage_matches']: break
                        except httpx.RequestError: pass
                        if proc.poll() is not None: raise RuntimeError('Gateway exited')
                        time.sleep(.1)
                    else: raise RuntimeError('Gateway did not start or loopback HTTP unavailable')
                    # No TestClient or fetch monkeypatch; this request reaches Uvicorn.
                    assert client.get('/v1/operations').status_code==401
                    h={'Authorization':'Bearer local-demo-token'}
                    for provider in ('MOCK_IDEMPOTENT','MOCK_UNSAFE'):
                        prepared=client.post('/v1/operations/prepare',headers=h,json={'business_operation_id':'http-'+provider,'provider':provider,'payload':{'revision':1}})
                        assert prepared.status_code==200,prepared.text
                        op=prepared.json()['operation_id']
                        assert client.post('/v1/actions/dispatch',headers=h,json={'operation_id':op,'simulate_timeout_after_commit':True}).json()['dispatch_state']=='CHANNEL_TIMEOUT'
                        plan=client.get(f'/v1/operations/{op}/recovery-plan',headers=h).json()
                        assert plan['same_key_evaluation']['dispatch_authorized'] == (provider=='MOCK_IDEMPOTENT')
                        assert client.post(f'/v1/operations/{op}/observe',headers=h).json()['effect_knowledge']=='EFFECT_CONFIRMED'
                        assert client.post('/v1/actions/dispatch',headers=h,json={'operation_id':op,'key_mode':'SAME_KEY'}).status_code==409
                    assert client.get('/demo').status_code==200
                    assert client.get('/assets/app.js').status_code==200
                    print('PASS: socket HTTP via Uvicorn, both receiver contracts, observation, recovery and assets',flush=True)
                if '--api-only' in sys.argv:
                    return
                from playwright.sync_api import sync_playwright
                with sync_playwright() as pw:
                    options={'headless':True,'args':['--no-sandbox','--no-proxy-server']}
                    binary=shutil.which('chromium') or shutil.which('chromium-browser')
                    if binary: options['executable_path']=binary
                    browser=pw.chromium.launch(**options)
                    try:
                        page=browser.new_page(viewport={'width':1440,'height':1050})
                        page.set_default_timeout(7000)
                        errors=[]
                        page.on('pageerror',lambda e: errors.append(str(e)))
                        assert page.goto(url+'/demo',timeout=7000).status==200
                        page.locator('#nextStep').click()
                        page.wait_for_function("document.querySelector('#guideSteps li[data-step=\"0\"]').classList.contains('complete')")
                        page.locator('#nextStep').click()
                        page.locator('#ghostCard').wait_for(state='visible')
                        page.locator('#nextStep').click()
                        page.wait_for_function("document.querySelector('#decisionResult').classList.contains('needs-observation') || document.querySelector('#decisionResult').classList.contains('blocked')")
                        page.locator('#nextStep').click()
                        page.wait_for_function("document.querySelector('#status').textContent === 'EFFECT_CONFIRMED'")
                        page.locator('#nextStep').click()
                        page.locator('.contrast-card').first.wait_for(state='visible')
                        assert page.locator('.contrast-card').count()==3
                        assert not errors,errors
                        print('PASS: real loopback Uvicorn HTTP and Chromium guided flow; no fetch bridge')
                    finally: browser.close()
            finally:
                proc.terminate(); proc.wait(timeout=10)


if __name__=='__main__': main()
