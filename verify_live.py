import os,sys,asyncio
from pathlib import Path
from mcp import ClientSession,StdioServerParameters
from mcp.client.stdio import stdio_client
root=Path(__file__).resolve().parent
async def main():
    async with stdio_client(StdioServerParameters(command=sys.executable,args=[str(root/'server.py')],env=dict(os.environ,ARCHVIZ_BRIDGE=str(root/'live')))) as streams:
        async with ClientSession(*streams) as c:
            await c.initialize()
            result=await c.call_tool('inspect_scene',dict(host=sys.argv[1]))
            print(result.content[:4])
            assert not result.isError
asyncio.run(main())
