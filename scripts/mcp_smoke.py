"""Real MCP stdio handshake with a live local HTTP gateway. Requires .[mcp,test]."""
import asyncio, json, os, socket, subprocess, sys, tempfile, time
from pathlib import Path
import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

async def test(env):
    async with stdio_client(StdioServerParameters(command=sys.executable,args=['-m','kiro_aftermath.mcp_bridge'],env=env)) as (read,write):
        async with ClientSession(read,write) as session:
            await session.initialize()
            tools=await session.list_tools()
            assert len(tools.tools)==19
            async def call(name, args):
                result=await session.call_tool('aftermath_'+name,args)
                assert not result.isError, result
                value=getattr(result,'structuredContent',None)
                return value if value is not None else json.loads(result.content[0].text)
            p=await call('prepare_effect',{'provider':'MOCK_UNSAFE','business_operation_id':'live-mcp-smoke','payload':{'revision':42}})
            op=p['operation_id']
            await call('request_dispatch',{'operation_id':op,'simulate_timeout_after_commit':True})
            assert (await call('inspect_effect',{'operation_id':op}))['effect_knowledge']=='UNKNOWN'
            assert (await call('preview_action',{'operation_id':op,'key_mode':'SAME_KEY'}))['verdict']!='ADMIT'
            assert (await call('request_observation',{'operation_id':op}))['effect_knowledge']=='EFFECT_CONFIRMED'
            print('PASS: real MCP stdio initialization, 19 tools and live gateway recovery')

def main():
    with tempfile.TemporaryDirectory() as t:
        with socket.socket() as sock:
            sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        env={**os.environ,'AFTERMATH_DB':str(Path(t)/'ledger.db'),'AFTERMATH_MOCK_DB':str(Path(t)/'receiver.db'),'AFTERMATH_PORT':str(port),'AFTERMATH_API_URL':f'http://127.0.0.1:{port}','AFTERMATH_DEV_SECRET':'mcp-smoke-local','AFTERMATH_BIND':'127.0.0.1'}
        proc=subprocess.Popen([sys.executable,'-m','kiro_aftermath.cli'],env=env)
        try:
            for i in range(100):
                try:
                    if httpx.get(env['AFTERMATH_API_URL']+'/healthz',timeout=.5,trust_env=False).status_code==200: break
                except httpx.HTTPError: pass
                if proc.poll() is not None: raise RuntimeError('gateway exited')
                time.sleep(.15)
            else: raise RuntimeError('gateway not ready')
            asyncio.run(asyncio.wait_for(test(env),timeout=45))
        finally:
            proc.terminate();proc.wait(timeout=10)

if __name__=='__main__':main()
