import asyncio,os,sys,json
from urllib.parse import urlsplit, parse_qs
from websockets.exceptions import InvalidStatus
import websockets
async def main():
    endpoint=os.environ.get("MCP_ENDPOINT", "").strip()
    url=urlsplit(endpoint)
    token=parse_qs(url.query).get("token", [""])[0]
    if url.scheme != "wss" or not url.hostname or not token or token in ("...", "********") or "..." in token or "*" in token:
        print("MCP configuration error: use complete wss endpoint from Xiaozhi", flush=True)
        while True:
            await asyncio.sleep(60)
    print("MCP endpoint format validated (credential hidden)", flush=True)
    delay=1
    while True:
        p=None
        try:
            async with websockets.connect(endpoint,ping_interval=20,open_timeout=20) as ws:
                p=await asyncio.create_subprocess_exec(sys.executable,'server.py',stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE)
                print('Xiaozhi WebSocket connected',flush=True); delay=1
                async def incoming():
                    async for msg in ws:
                        obj=json.loads(msg); p.stdin.write((json.dumps(obj)+'\n').encode()); await p.stdin.drain()
                async def outgoing():
                    while line:=await p.stdout.readline(): await ws.send(line.decode().strip())
                tasks=[asyncio.create_task(incoming()),asyncio.create_task(outgoing())]
                try:
                    done,_=await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                    for task in done: task.result()
                finally:
                    for t in tasks:t.cancel()
                    await asyncio.gather(*tasks,return_exceptions=True)
        except InvalidStatus as e:
            status=e.response.status_code
            print(f"MCP handshake rejected: HTTP {status}", flush=True)
            hints={401:"Check endpoint credential and agent",403:"Check authorization, endpoint validity or network policy",404:"Check exact endpoint path",429:"Rate limited; retry later",400:"Check URL and WebSocket handshake"}
            print(hints.get(status,"Check XiaoZhi endpoint availability and HTTP response status"),flush=True)
        except Exception as e:
            print('Connection retry:',type(e).__name__,flush=True)
        finally:
            if p and p.returncode is None:
                p.terminate(); await p.wait()
        await asyncio.sleep(delay); delay=min(delay*2,60)
if __name__=='__main__': asyncio.run(main())
