"""Exercise a real MCP client, stdio server and temporary headless Blender scene."""
import asyncio
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

ROOT = Path(__file__).resolve().parent

async def test():
    with tempfile.TemporaryDirectory() as home:
        env = dict(os.environ, HOME=home, USERPROFILE=home)
        loop = "import bpy; bpy.data.objects['Cube'].hide_render=True; import time\nfor i in range(2400):\n poll('blender',dispatch)\n time.sleep(.05)"
        bootstrap = "import runpy; g=runpy.run_path(" + repr(str(ROOT/'blender_host.py')) + "); exec(" + repr(loop) + ",g)"
        host = subprocess.Popen(["blender","-b","--factory-startup","--python-expr",bootstrap],env=env)
        try:
            params = StdioServerParameters(command=sys.executable,args=[str(ROOT/"server.py")],env=env)
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()
                names = {t.name for t in (await client.list_tools()).tools}
                assert {"inspect_scene","model_object","check_object"} <= names
                spec = dict(host="blender",name="KitchenBase",shape="box",size_cm=[60,55,80],center_cm=[0,0,40],rgb=[.3,.5,.4])
                for width in (60,90):
                    spec["size_cm"][0] = width
                    assert not (await client.call_tool("model_object",spec)).isError
                    result = await client.call_tool("check_object",dict(host="blender",name="KitchenBase"))
                    import json
                    bounds = json.loads(result.content[0].text)
                    assert abs(bounds["max_cm"][0]-width/2)<.001
                spec.update(name="Leg",shape="cylinder",center_cm=[500,500,40])
                assert not (await client.call_tool("model_object",spec)).isError
                spec.update(name="Cube")
                assert (await client.call_tool("model_object",spec)).isError
                spec.update(name="Invalid",size_cm=[-1,2,3])
                assert (await client.call_tool("model_object",spec)).isError
                print("PASS: MCP discovery, creation, dimension repair, cylinder, collision and invalid size")
                import base64
                async def call(tool,**args):
                    result=await client.call_tool(tool,args)
                    if result.isError: raise RuntimeError(result.content[0].text)
                    if tool=="frame_render":
                        assert len(result.content)==2
                        call.render_id=result.content[0].text
                        return result.content[1]
                    return result.content[0]
                await call("build_stage",host="blender",parts=[
                    dict(name="Top",size=[96,60,4],position=[0,0,82],color=[.8,.7,.55],bevel_cm=.6),
                    dict(name="Ground",size=[2000,2000,2],position=[0,0,-1],color=[.45,.45,.45]),
                    *[dict(name=f"Slat{i}",size=[2,2,74],position=[-42+3*i,-28,41],color=[.18,.32,.25],bevel_cm=.3) for i in range(29)]])
                assert list(Path(home).rglob("*.blend"))
                settings=dict(host="blender",eye_cm=[125,-240,120],target_cm=[0,0,43],lens_mm=45)
                img=await call("frame_render",**settings)
                ref=Path(home)/"ArchvizAssets"
                ref.mkdir()
                (ref/"example.png").write_bytes(base64.b64decode(img.data))
                await call("reference_image",filename="example.png")
                await call("compare_preview",filename="example.png",render_id=call.render_id)
                await call("build_stage",host="blender",parts=[dict(name="MaterialTest",size=[10,10,10],position=[400,400,0],color=[1,1,1],texture="example.png",rough_map="example.png")])
                assert (await client.call_tool("reference_image",dict(filename="../example.png"))).isError
                (ROOT/"demo.png").write_bytes(base64.b64decode(img.data))
                print("PASS batch, backup, camera, Cycles, image, traversal")
                if os.getenv("TEST_EEVEE"):
                    await call("frame_render",**settings,engine="eevee")
                    print("PASS EEVEE")
        finally:
            host.terminate()
            host.wait()
if __name__ == "__main__":
    asyncio.run(test())
