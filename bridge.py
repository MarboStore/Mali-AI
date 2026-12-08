import asyncio,os,sys,json
import websockets
async def main():
    delay=1
    while True:
        p=None
        try:
            async with websockets.connect(os.environ['MCP_ENDPOINT'],ping_interval=20,open_timeout=20) as ws:
                p=await asyncio.create_subprocess_exec(sys.executable,'server.py',stdin=asyncio.subprocess.PIPE,stdout=asyncio.subprocess.PIPE)
                print('Xiaozhi WebSocket connected',flush=True); delay=1
                async def incoming():
                    async for msg in ws:
                        obj=json.loads(msg); p.stdin.write((json.dumps(obj)+'\n').encode()); await p.stdin.drain()
                async def outgoing():
                    while line:=await p.stdout.readline(): await ws.send(line.decode().strip())
                tasks=[asyncio.create_task(incoming()),asyncio.create_task(outgoing())]
                try:
                    await asyncio.wait(tasks,return_when=asyncio.FIRST_COMPLETED)
                finally:
                    for t in tasks:t.cancel()
                    await asyncio.gather(*tasks,return_exceptions=True)
        except Exception as e: print('Connection retry:',type(e).__name__,flush=True)
        finally:
            if p and p.returncode is None:
                p.terminate(); await p.wait()
        await asyncio.sleep(delay); delay=min(delay*2,60)
if __name__=='__main__': asyncio.run(main())
