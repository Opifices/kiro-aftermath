"""Exercise native app adapter over real local HTTP; synthetic Crew signatures.
This does not launch or impersonate a real Kiro Crew host.
"""
import base64, hashlib, hmac, json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
import httpx
ROOT=Path(__file__).resolve().parents[1]
SECRET='ephemeral-test-crew-secret'

def port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0)); return s.getsockname()[1]

def signed(path,kind='owner-session'):
    ts=int(time.time()); bh=hashlib.sha256(b'').hexdigest()
    claim={'issuedAt':ts,'kind':kind,'ownerId':'test-owner' if kind=='owner-session' else '', 'requestId':os.urandom(16).hex(),'version':1}
    enc=base64.urlsafe_b64encode(json.dumps(claim,sort_keys=True,separators=(',',':')).encode()).decode().rstrip('=')
    sign=lambda x:hmac.new(SECRET.encode(),x.encode(),hashlib.sha256).hexdigest()
    return {'X-KiroCrew-Proxy':f'{ts}:'+sign(f'{ts}:GET:{path}:{bh}'),'X-KiroCrew-Principal':enc+'.'+sign('\n'.join(['kirocrew-proxy-principal-v1',str(ts),'GET',path,bh,enc]))}

def wait(client,path,proc):
    for _ in range(80):
        try:
            if client.get(path).status_code==200:return
        except httpx.RequestError:pass
        if proc.poll() is not None:raise RuntimeError('Process exited')
        time.sleep(.1)
    raise RuntimeError('Startup failed')

def main():
    with tempfile.TemporaryDirectory() as tmp:
        gateway,crew=port(),port()
        env={**os.environ,'AFTERMATH_BIND':'127.0.0.1','AFTERMATH_PORT':str(gateway),'AFTERMATH_API_URL':f'http://127.0.0.1:{gateway}','AFTERMATH_DEV_SECRET':'local-demo-token','AFTERMATH_TENANT':'local-tenant','AFTERMATH_PRINCIPAL':'local-developer','AFTERMATH_DB':str(Path(tmp)/'ledger.db'),'AFTERMATH_MOCK_DB':str(Path(tmp)/'receiver.db'),'PORT':str(crew),'KIROCREW_PROXY_SECRET':SECRET}
        p=[]
        try:
            p.append(subprocess.Popen([sys.executable,'-m','kiro_aftermath.cli'],cwd=ROOT,env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
            p.append(subprocess.Popen([sys.executable,str(ROOT/'crew-app/backend/server.py')],env=env,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL))
            with httpx.Client(base_url=f'http://127.0.0.1:{gateway}',trust_env=False,timeout=10,headers={'Authorization':'Bearer local-demo-token'}) as a,httpx.Client(base_url=f'http://127.0.0.1:{crew}',trust_env=False,timeout=10) as b:
                wait(a,'/healthz',p[0]);wait(b,'/health',p[1]);
                assert b.get('/api/operations').status_code==403
                assert b.get('/api/operations',headers=signed('/api/operations','app-token')).status_code==403
                captured=signed('/api/operations')
                assert b.get('/api/operations',headers=captured).status_code==200
                assert b.get('/api/operations',headers=captured).status_code==403
                op=a.post('/v1/operations/prepare',json={'business_operation_id':'crew-native-socket','provider':'MOCK_UNSAFE','payload':{'revision':1}}).json()['operation_id']
                assert a.post('/v1/actions/dispatch',json={'operation_id':op,'simulate_timeout_after_commit':True}).json()['dispatch_state']=='CHANNEL_TIMEOUT'
                def get(path):
                    r=b.get(path,headers=signed(path));assert r.status_code==200,r.text;return r.json()
                assert get('/api/operations')['operations'][0]['operation_id']==op
                plan=f'/api/operations/{op}/plan';assert get(plan)['effect_knowledge']=='UNKNOWN'
                assert a.post(f'/v1/operations/{op}/observe').json()['effect_knowledge']=='EFFECT_CONFIRMED'
                result=get(plan);assert result['effect_knowledge']=='EFFECT_CONFIRMED' and result['same_key_preview']['verdict']=='BLOCK' and result['authority']=='NONE'
                assert get(f'/api/operations/{op}/timeline')['events'][-1]['event_type']=='PROVIDER_OBSERVATION'
                assert b.post('/api/dispatch',json={'operation_id':op}).status_code==405
                assert b.get('/api/dispatch',headers=signed('/api/dispatch')).status_code==404
                assert len(a.get(f'/v1/operations/{op}/timeline').json()['attempts'])==1
                print('PASS: real loopback gateway + app backend, signed test owner GETs, same operation ID, non-owner/unsigned/mutation refused, exactly one dispatch')
        finally:
            for proc in p:proc.terminate()
            for proc in p:proc.wait(timeout=10)

if __name__=='__main__':main()
