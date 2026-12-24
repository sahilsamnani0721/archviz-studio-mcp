import os
os.environ["no_proxy"]="*"
os.environ["NO_PROXY"]="*"
import asyncio,sys,subprocess,time,json
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
async def test():
    async with streamable_http_client("http://127.0.0.1:8000/mcp") as (r,w,_),ClientSession(r,w) as c:
        await c.initialize()
        assert len((await c.list_tools()).tools)>=8
        assert (await c.list_prompts()).prompts[0].name=="reconstruct"
        result=await c.call_tool("estimate_lens",dict(width=1000,height=600,vp_left=[-500,300],vp_right=[1500,300]))
        assert json.loads(result.content[0].text)["data"]==36
        print("PASS HTTP discovery, prompt, focal length")
if __name__=="__main__":
    server=subprocess.Popen([sys.executable,"server.py","--http"])
    try:
        time.sleep(3)
        if server.poll() is not None: raise RuntimeError("Server startup failed")
        asyncio.run(test())
    finally:
        server.terminate()
        server.wait()
