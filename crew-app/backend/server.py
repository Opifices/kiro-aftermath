"""Read-only local Aftermath adapter for the Kiro Crew App Kit 0.14.
No database, no effect dispatch, no network destination chosen by the browser.
The Crew gateway authenticates the owner and signs the forwarded request.
"""
from __future__ import annotations
import base64
import hashlib
import hmac
import http.client
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
import re
import time
from threading import Lock
from urllib.parse import urlsplit
from uuid import UUID

MAX_BYTES = 2 * 1024 * 1024
HEX64 = re.compile(r'[0-9a-f]{64}\Z')
HEX32 = re.compile(r'[0-9a-f]{32}\Z')


class PrincipalReplayCache:
    """One bounded, thread-safe cache per backend process; fail closed when full."""
    def __init__(self, max_entries=4096):
        self.entries = {}
        self.lock = Lock()
        self.max_entries = max_entries

    def consume(self, request_id, issued, now):
        with self.lock:
            self.entries = {key: expiry for key, expiry in self.entries.items() if expiry >= now}
            if request_id in self.entries or len(self.entries) >= self.max_entries:
                return False
            self.entries[request_id] = issued + 60
            return True


principal_replays = PrincipalReplayCache()


def owner_request(headers, target, secret, now=None, replay_cache=None):
    """Verify the documented body-bound proxy MAC and owner-session claim.
    Only GET with an empty body is served. A handler consumes each principal claim once.
    See the version-pinned Crew App Kit API reference in README.
    """
    if not secret or not target.startswith('/api/'):
        return False
    now = time.time() if now is None else now
    empty_hash = hashlib.sha256(b'').hexdigest()
    try:
        ts, mac = headers.get('X-KiroCrew-Proxy', '').split(':', 1)
        if not re.fullmatch(r'[0-9]{1,12}', ts) or not HEX64.fullmatch(mac) or abs(now-int(ts))>60:
            return False
        key = secret.encode('utf-8')
        expected = hmac.new(key, f'{ts}:GET:{target}:{empty_hash}'.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(mac, expected):
            return False
        encoded, claim_mac = headers.get('X-KiroCrew-Principal', '').rsplit('.', 1)
        if len(encoded)>4096 or not re.fullmatch(r'[A-Za-z0-9_-]+',encoded) or not HEX64.fullmatch(claim_mac):
            return False
        claim = json.loads(base64.urlsafe_b64decode(encoded+'='*(-len(encoded)%4)))
        if not isinstance(claim,dict) or set(claim)!={'issuedAt','kind','ownerId','requestId','version'}:
            return False
        issued=claim['issuedAt']
        if type(issued) is not int or abs(now-issued)>60 or type(claim['version']) is not int or claim['version']!=1:
            return False
        if claim['kind']!='owner-session' or not isinstance(claim['ownerId'],str) or not claim['ownerId'] or not isinstance(claim['requestId'],str) or not HEX32.fullmatch(claim['requestId']):
            return False
        msg='\n'.join(['kirocrew-proxy-principal-v1',str(issued),'GET',target,empty_hash,encoded])
        if not hmac.compare_digest(claim_mac,hmac.new(key,msg.encode(),hashlib.sha256).hexdigest()):
            return False
        return replay_cache is None or replay_cache.consume(claim['requestId'], issued, now)
    except (ValueError,TypeError,UnicodeError,OverflowError,KeyError):
        return False


def gateway_config():
    url=urlsplit(os.getenv('AFTERMATH_API_URL','http://127.0.0.1:8765'))
    if url.scheme!='http' or url.hostname not in ('127.0.0.1','localhost','::1') or url.port is None or url.username is not None or url.password is not None or url.query or url.fragment or url.path not in ('','/'):
        raise ValueError('Local Aftermath HTTP endpoint required')
    values=[os.getenv('AFTERMATH_DEV_SECRET','local-demo-token'),os.getenv('AFTERMATH_TENANT','local-tenant'),os.getenv('AFTERMATH_PRINCIPAL','local-developer')]
    if any(not v or v!=v.strip() or len(v)>512 or any(ord(c)<32 or ord(c)>126 for c in v) for v in values):
        raise ValueError('Invalid local Aftermath configuration')
    return url.hostname,url.port,{'Authorization':'Bearer '+values[0],'X-Tenant':values[1],'X-Principal':values[2]}


def read_gateway(path):
    host,port,headers=gateway_config()
    con=http.client.HTTPConnection(host,port,timeout=8)
    try:
        con.request('GET',path,headers=headers)
        res=con.getresponse()
        if res.status!=200:
            raise RuntimeError(f'Aftermath read refused (HTTP {res.status})')
        raw=res.read(MAX_BYTES+1)
        if len(raw)>MAX_BYTES: raise RuntimeError('Aftermath response too large')
        obj=json.loads(raw)
        if not isinstance(obj,dict): raise RuntimeError('Invalid Aftermath response')
        return obj
    finally:
        con.close()


def route(target, read=read_gateway):
    """Explicit GET allowlist, minimal projection, no payloads or credentials forwarded."""
    if target=='/api/operations':
        obj=read('/v1/operations')
        rows=obj['operations']
        if not isinstance(rows,list): raise ValueError('Invalid operations')
        fields=('operation_id','business_operation_id','provider','transport_state','effect_knowledge','historical_knowledge','evidence_validity','multiplicity')
        return {'operations':[{k:r[k] for k in fields} for r in rows[:100]],'scope':'LOCAL_SIMULATOR_ONLY'}
    match=re.fullmatch(r'/api/operations/([0-9a-f-]{36})/(plan|timeline)',target)
    if not match: raise LookupError('No such read-only route')
    op,kind=match.groups()
    if str(UUID(op))!=op: raise LookupError('Invalid operation ID')
    data=read(f'/v1/operations/{op}/'+('recovery-plan' if kind=='plan' else 'timeline'))
    if data.get('operation_id')!=op: raise ValueError('Operation mismatch')
    if kind=='timeline':
        return {'operation_id':op,'events':[{k:e[k] for k in ('event_type','occurred_at','digest_valid')} for e in data['events'][-100:]],'scope':'HISTORICAL_LEDGER_ONLY'}
    fields=('operation_id','provider','effect_knowledge','evidence_validity','proposal','residual_obligations','scope')
    result={k:data[k] for k in fields}
    result['same_key_preview']={k:data['same_key_evaluation'][k] for k in ('verdict','reason_code')}
    result['authority']='NONE'
    return result


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_): pass  # no operation identifiers or credentials in logs
    def reply(self,status,data):
        body=json.dumps(data,ensure_ascii=True).encode()
        self.send_response(status);self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)));self.end_headers();self.wfile.write(body)
    def do_GET(self):
        if self.path=='/health':
            return self.reply(200,{'status':'ok'})
        if self.headers.get('Content-Length','0')!='0' or self.headers.get('Transfer-Encoding') or not owner_request(self.headers,self.path,os.getenv('KIROCREW_PROXY_SECRET',''),replay_cache=principal_replays):
            return self.reply(403,{'error':'Crew owner-session authentication required'})
        try: return self.reply(200,route(self.path))
        except LookupError: return self.reply(404,{'error':'No such read-only route'})
        except (ValueError,TypeError,KeyError,OSError,RuntimeError,http.client.HTTPException):
            return self.reply(503,{'error':'Local Aftermath unavailable or evidence read refused. Check gateway and identity.'})
    def do_POST(self): self.reply(405,{'error':'Read-only adapter'})
    do_PUT=do_PATCH=do_DELETE=do_POST

if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',int(os.environ['PORT'])),Handler).serve_forever()
