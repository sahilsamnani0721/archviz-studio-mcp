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
                    envelope = json.loads(result.content[0].text)
                    bounds = envelope["data"]
                    assert abs(bounds["max_cm"][0]-width/2)<.001
                spec.update(name="Leg",shape="cylinder",center_cm=[500,500,40])
                assert not (await client.call_tool("model_object",spec)).isError
                spec.update(name="Cube")
                collision = await client.call_tool("model_object",spec)
                assert not json.loads(collision.content[0].text)["ok"]
                spec.update(name="Invalid",size_cm=[-1,2,3])
                invalid = await client.call_tool("model_object",spec)
                assert not json.loads(invalid.content[0].text)["ok"]
                print("PASS: MCP discovery, creation, dimension repair, cylinder, collision and invalid size")
                import base64
                async def call(tool,**args):
                    result=await client.call_tool(tool,args)
                    if result.isError: raise RuntimeError(result.content[0].text)
                    if tool=="frame_render":
                        assert len(result.content)==2
                        envelope=json.loads(result.content[0].text)
                        assert envelope["ok"] is True
                        call.render_id=envelope["data"][0]
                        return result.content[1]
                    return result.content[0]
                checkpoint = await call("create_checkpoint",host="blender",name="SmokeCheckpoint")
                assert json.loads(checkpoint.text)["ok"]
                checkpoints = await call("list_checkpoints",host="blender")
                assert "SmokeCheckpoint" in json.loads(checkpoints.text)["data"]["checkpoints"]
                await call("build_stage",host="blender",parts=[
                    dict(name="Top",size=[96,60,4],position=[0,0,82],color=[.8,.7,.55],bevel_cm=.6),
                    dict(name="Ground",size=[2000,2000,2],position=[0,0,-1],color=[.45,.45,.45]),
                    *[dict(name=f"Slat{i}",size=[2,2,74],position=[-42+3*i,-28,41],color=[.18,.32,.25],bevel_cm=.3) for i in range(29)]])
                assert list(Path(home).rglob("*.blend"))
                restored = await call("restore_checkpoint",host="blender",name="SmokeCheckpoint")
                assert json.loads(restored.text)["ok"]
                restored_result = await client.call_tool("inspect_scene",dict(host="blender"))
                restored_names = set(json.loads(restored_result.content[0].text)["data"])
                assert "Top" not in restored_names
                await call("object_create",host="blender",args={"name":"UndoTarget","shape":"cube"})
                await call("undo_last",host="blender")
                undone_result = await client.call_tool("inspect_scene",dict(host="blender"))
                undone_names = set(json.loads(undone_result.content[0].text)["data"])
                assert "UndoTarget" not in undone_names
                settings=dict(host="blender",eye_cm=[125,-240,120],target_cm=[0,0,43],lens_mm=45)
                img=await call("frame_render",**settings)
                ref=Path(home)/"ArchvizAssets"
                ref.mkdir()
                (ref/"example.png").write_bytes(base64.b64decode(img.data))
                await call("reference_image",filename="example.png")
                await call("compare_preview",filename="example.png",render_id=call.render_id)
                await call("build_stage",host="blender",parts=[dict(name="MaterialTest",size=[10,10,10],position=[400,400,0],color=[1,1,1],texture="example.png",rough_map="example.png")])
                traversal = await client.call_tool("reference_image",dict(filename="../example.png"))
                assert not json.loads(traversal.content[0].text)["ok"]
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
