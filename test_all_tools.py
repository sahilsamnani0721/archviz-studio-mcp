"""Exercise all 286 registered MCP tools against a live Blender application."""
import asyncio
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parent


class AllToolsTests(unittest.IsolatedAsyncioTestCase):
    async def test_every_registered_tool(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, USERPROFILE=home)
            loop = "import bpy; bpy.data.objects['Cube'].hide_render=True; import time\nfor i in range(2400):\n poll('blender',dispatch)\n time.sleep(.05)"
            bootstrap = "import runpy; g=runpy.run_path(" + repr(str(ROOT / "blender_host.py")) + "); exec(" + repr(loop) + ",g)"
            host = subprocess.Popen(["blender", "-b", "--factory-startup", "--python-expr", bootstrap], env=env)
            try:
                params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], env=env)
                async with stdio_client(params) as streams, ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {tool.name: tool for tool in (await client.list_tools()).tools}
                    self.assertEqual(len(tools), 286)
                    failures = []

                    async def call(name, args):
                        try:
                            result = await asyncio.wait_for(client.call_tool(name, args), timeout=30)
                        except asyncio.TimeoutError:
                            failures.append((name, "30-second tool timeout"))
                            return None
                        if result.isError:
                            failures.append((name, result.content[0].text))
                            return None
                        try:
                            envelope = json.loads(result.content[0].text)
                        except Exception:
                            failures.append((name, "No structured JSON envelope"))
                            return None
                        if not envelope["ok"]:
                            failures.append((name, envelope["error"]))
                        return envelope["data"]

                    async def generated(name, args):
                        print("CALL", name, args, flush=True)
                        return await call(name, {"host": "blender", "args": args})

                    # Create a stable state for the 264 generated tools.
                    await generated("object_create", {"name": "TestObject", "shape": "cube", "dimensions": [2, 3, 4]})
                    await generated("object_create", {"name": "BooleanCutter", "shape": "cube", "location": [0, 0, 1]})
                    await generated("mesh_create", {"name": "TestMesh", "shape": "cylinder"})
                    await generated("boolean_create", {"name": "TestObject", "target": "BooleanCutter", "operation": "DIFFERENCE"})
                    await generated("modifier_create", {"name": "TestObject", "type": "BEVEL", "settings": {"width": .1}})
                    await generated("architect_create", {"name": "TestRoom", "template": "room", "dimensions": [4, 5, 3]})
                    await generated("material_create", {"name": "TestMaterial", "preset": "wood"})
                    await generated("uv_create", {"name": "TestObject", "uv_name": "TestUV"})
                    await generated("geometry_create", {"name": "TestObject", "group": "TestGroup"})
                    await generated("lighting_create", {"name": "TestLight", "type": "AREA", "energy": 500})
                    await generated("camera_create", {"name": "TestCamera", "lens": 35})
                    await generated("animation_create", {"name": "TestObject", "frame": 1, "location": [1, 0, 0]})
                    await generated("rigging_create", {"name": "TestRig", "human": True})
                    await generated("sculpt_create", {"name": "TestObject"})
                    await generated("sculpt_edit", {"name": "TestObject", "mode": "OBJECT"})
                    await generated("curve_create", {"name": "TestCurve", "kind": "bezier"})
                    await generated("physics_create", {"name": "TestObject", "kind": "rigid"})
                    await generated("render_create", {"engine": "BLENDER_EEVEE", "width": 64, "height": 64, "samples": 8})
                    await generated("compositor_create", {"name": "TestComposite", "node_type": "CompositorNodeBrightContrast"})
                    await generated("sequencer_create", {"name": "TestStrip", "kind": "color", "start": 1, "end": 10})
                    await generated("file_create", {"path": str(Path(home) / "test.blend")})
                    await generated("asset_create", {"root": str(Path(home) / "assets"), "name": "Oak", "path": str(Path(home) / "assets" / "Oak.png"), "tags": ["wood"]})
                    await generated("workflow_create", {"kind": "plan", "steps": ["blockout", "materials"]})
                    await generated("scene_create", {"name": "TestCollection", "kind": "collection"})
                    await generated("scene_create", {"name": "DeleteScene", "kind": "scene"})
                    await generated("workflow_backup", {"path": str(Path(home) / "checkpoints"), "name": "DeleteCheckpoint"})

                    temp_asset = Path(home) / "assets" / "Oak.png"
                    temp_asset.write_bytes(b"\x89PNG\r\n\x1a\n")
                    temp_delete = Path(home) / "delete.blend"
                    temp_delete.write_bytes(b"test")
                    domain_obj = Path(home) / "domain.obj"
                    domain_obj.write_text("o Test\nv 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 3\n")
                    temp_render = Path(home) / "render.png"
                    temp_render.write_bytes(b"test")

                    # Exercise every generated tool with valid domain-specific arguments.
                    resume = os.getenv("ALL_TOOLS_RESUME", "")
                    started = not resume
                    for domain in (
                        "scene", "object", "mesh", "boolean", "modifier", "architect",
                        "material", "uv", "geometry", "lighting", "camera", "animation",
                        "rigging", "sculpt", "curve", "physics", "render", "compositor",
                        "sequencer", "file", "asset", "workflow",
                    ):
                        for action in (
                            "get_info", "create", "edit", "delete", "apply", "configure",
                            "query", "list", "import", "export", "validate", "backup",
                        ):
                            name = f"{domain}_{action}"
                            if not started:
                                if name == resume:
                                    started = True
                                else:
                                    continue
                            args = {}
                            if action == "get_info":
                                if domain in {"object", "mesh", "material", "boolean", "modifier", "architect", "uv", "geometry", "lighting", "camera", "animation", "rigging", "sculpt", "curve", "physics", "compositor", "sequencer", "file", "asset", "workflow"}:
                                    args["name"] = {
                                        "object": "TestObject", "mesh": "TestMesh", "material": "TestMaterial",
                                        "boolean": "TestObject", "modifier": "TestObject", "architect": "TestRoom_floor",
                                        "uv": "TestObject", "geometry": "TestObject", "lighting": "TestLight",
                                        "camera": "TestCamera", "animation": "TestObject", "rigging": "TestRig",
                                        "sculpt": "TestObject", "curve": "TestCurve", "physics": "TestObject",
                                        "compositor": "TestComposite", "sequencer": "TestStrip",
                                        "file": str(Path(home) / "test.blend"), "asset": str(temp_asset),
                                        "workflow": "DeleteCheckpoint",
                                    }[domain]
                            elif action == "create":
                                args = {
                                    "scene": {"name": "CreatedCollection", "kind": "collection"},
                                    "object": {"name": "CreatedObject", "shape": "cube"},
                                    "mesh": {"name": "CreatedMesh", "shape": "cylinder"},
                                    "boolean": {"name": "TestObject", "target": "BooleanCutter", "operation": "DIFFERENCE"},
                                    "modifier": {"name": "TestObject", "type": "BEVEL", "settings": {"width": .1}},
                                    "architect": {"name": "CreatedRoom", "template": "room", "dimensions": [4, 5, 3]},
                                    "material": {"name": "CreatedMaterial", "preset": "wood"},
                                    "uv": {"name": "TestObject", "uv_name": "CreatedUV"},
                                    "geometry": {"name": "TestObject", "group": "CreatedGroup"},
                                    "lighting": {"name": "CreatedLight", "type": "AREA"},
                                    "camera": {"name": "CreatedCamera", "lens": 35},
                                    "animation": {"name": "TestObject", "frame": 2, "location": [2, 0, 0]},
                                    "rigging": {"name": "CreatedRig", "human": True},
                                    "sculpt": {"name": "TestObject"},
                                    "curve": {"name": "CreatedCurve", "kind": "bezier"},
                                    "physics": {"name": "TestObject", "kind": "rigid"},
                                    "render": {"engine": "BLENDER_EEVEE", "width": 64, "height": 64},
                                    "compositor": {"name": "CreatedComposite", "node_type": "CompositorNodeBrightContrast"},
                                    "sequencer": {"name": "CreatedStrip", "kind": "color", "start": 1, "end": 10},
                                    "file": {"path": str(Path(home) / "created.blend")},
                                    "asset": {"root": str(Path(home) / "assets"), "name": "CreatedAsset", "tags": ["test"]},
                                    "workflow": {"kind": "plan", "steps": ["blockout"]},
                                }[domain]
                            elif action == "edit":
                                args = {
                                    "scene": {"name": "TestCollection", "frame_start": 1},
                                    "object": {"name": "TestObject", "location": [1, 0, 0]},
                                    "mesh": {"name": "TestMesh", "operation": "bevel", "offset": .05, "segments": 2},
                                    "boolean": {"name": "TestObject", "location": [1, 0, 0]},
                                    "modifier": {"name": "TestObject", "location": [1, 0, 0]},
                                    "architect": {"name": "TestRoom_floor", "location": [0, 0, 0]},
                                    "material": {"name": "TestMaterial", "inputs": {"Roughness": .6}},
                                    "uv": {"name": "TestObject", "operation": "smart"},
                                    "geometry": {"name": "TestObject", "settings": {"show_in_editmode": True}},
                                    "lighting": {"name": "TestLight", "energy": 650},
                                    "camera": {"name": "TestCamera", "lens": 45},
                                    "animation": {"name": "TestObject", "interpolation": "BEZIER"},
                                    "rigging": {"name": "TestRig", "location": [0, 0, 0]},
                                    "sculpt": {"name": "TestObject", "mode": "OBJECT"},
                                    "curve": {"name": "TestCurve", "location": [0, 0, 0]},
                                    "physics": {"name": "TestObject", "settings": {"mass": 2}},
                                    "render": {"engine": "BLENDER_EEVEE", "width": 64, "height": 64},
                                    "compositor": {"node": "TestComposite", "inputs": {"Brightness": .5}},
                                    "sequencer": {"name": "TestStrip", "settings": {"blend_type": "ALPHA_OVER"}},
                                    "file": {"path": str(Path(home) / "test.blend")},
                                    "asset": {"path": str(temp_asset), "tags": ["updated"]},
                                    "workflow": {"kind": "plan", "steps": ["materials"]},
                                }[domain]
                            elif action == "delete":
                                args = {
                                    "scene": {"name": "DeleteScene"},
                                    "object": {"name": "BooleanCutter"},
                                    "mesh": {"name": "TestMesh"},
                                    "boolean": {"name": "TestObject"},
                                    "modifier": {"name": "TestObject", "modifier": "BEVEL"},
                                    "architect": {"name": "TestRoom_floor"},
                                    "material": {"name": "TestMaterial"},
                                    "uv": {"name": "TestObject"},
                                    "geometry": {"name": "TestObject"},
                                    "lighting": {"name": "TestLight"},
                                    "camera": {"name": "TestCamera"},
                                    "animation": {"name": "TestObject"},
                                    "rigging": {"name": "TestRig"},
                                    "sculpt": {"name": "TestObject"},
                                    "curve": {"name": "TestCurve"},
                                    "physics": {"name": "TestObject"},
                                    "render": {"path": str(temp_render)},
                                    "compositor": {"node": "TestComposite"},
                                    "sequencer": {"name": "TestStrip"},
                                    "file": {"path": str(temp_delete)},
                                    "asset": {"path": str(temp_asset)},
                                    "workflow": {"name": str(Path(home) / "checkpoints" / "DeleteCheckpoint.blend")},
                                }[domain]
                            elif action == "apply":
                                args = {
                                    "scene": {"frame": 1}, "object": {"name": "TestObject"},
                                    "mesh": {"name": "TestMesh"}, "boolean": {"name": "TestObject"},
                                    "modifier": {"name": "TestObject"}, "architect": {"name": "TestRoom_floor"},
                                    "material": {"name": "TestObject", "material": "TestMaterial"},
                                    "uv": {"name": "TestObject"}, "geometry": {"name": "TestObject", "modifier": "TestGroup"},
                                    "lighting": {"name": "TestLight"}, "camera": {"name": "TestCamera"},
                                    "animation": {"name": "TestObject", "frame": 2}, "rigging": {"name": "TestObject"},
                                    "sculpt": {"name": "TestObject"}, "curve": {"name": "TestCurve"},
                                    "physics": {"name": "TestObject"}, "render": {"write_still": False},
                                    "compositor": {"node": "TestComposite"}, "sequencer": {"name": "TestStrip"},
                                    "file": {"path": str(Path(home) / "test.blend")},
                                    "asset": {"path": str(temp_asset)}, "workflow": {"path": str(Path(home) / "workflow.blend")},
                                }[domain]
                            elif action == "configure":
                                args = {
                                    "scene": {"frame_start": 1, "frame_end": 100},
                                    "object": {"name": "TestObject", "settings": {"hide_render": False}},
                                    "mesh": {"name": "TestMesh", "settings": {"show_wire": True}},
                                    "boolean": {"name": "TestObject", "settings": {"hide_render": False}},
                                    "modifier": {"name": "TestObject", "settings": {"hide_render": False}},
                                    "architect": {"name": "TestRoom_floor", "settings": {"hide_render": False}},
                                    "material": {"name": "TestObject", "inputs": {"Roughness": .5}},
                                    "uv": {"name": "TestObject", "settings": {"hide_render": False}},
                                    "geometry": {"name": "TestObject", "settings": {"show_in_editmode": True}},
                                    "lighting": {"name": "TestLight", "energy": 700},
                                    "camera": {"name": "TestCamera", "lens": 50},
                                    "animation": {"name": "TestObject", "interpolation": "LINEAR"},
                                    "rigging": {"name": "TestRig", "settings": {"show_in_front": True}},
                                    "sculpt": {"name": "TestObject", "settings": {"hide_render": False}},
                                    "curve": {"name": "TestCurve", "settings": {"hide_render": False}},
                                    "physics": {"name": "TestObject", "settings": {"mass": 3}},
                                    "render": {"engine": "BLENDER_EEVEE", "width": 64, "height": 64},
                                    "compositor": {"node": "TestComposite", "inputs": {"Brightness": .25}},
                                    "sequencer": {"name": "TestStrip", "settings": {"blend_type": "ALPHA_OVER"}},
                                    "file": {"path": str(Path(home) / "test.blend")},
                                    "asset": {"path": str(temp_asset), "tags": ["configured"]},
                                    "workflow": {"kind": "plan", "steps": ["lighting"]},
                                }[domain]
                            elif action == "query":
                                args = {"name": {
                                    "scene": "TestCollection", "object": "TestObject", "mesh": "TestMesh",
                                    "boolean": "TestObject", "modifier": "TestObject", "architect": "TestRoom_floor",
                                    "material": "TestObject", "uv": "TestObject", "geometry": "TestObject",
                                    "lighting": "TestLight", "camera": "TestCamera", "animation": "TestObject",
                                    "rigging": "TestRig", "sculpt": "TestObject", "curve": "TestCurve",
                                    "physics": "TestObject", "render": "TestObject", "compositor": "TestComposite",
                                    "sequencer": "TestStrip", "file": str(Path(home) / "test.blend"),
                                    "asset": str(temp_asset), "workflow": "DeleteCheckpoint",
                                }[domain]}
                            elif action == "list":
                                args = {"root": str(Path(home) / "assets")} if domain == "asset" else {}
                            elif action in {"import", "export"}:
                                args = {"path": str(Path(home) / "domain.obj")}
                            elif action == "validate":
                                if domain == "curve":
                                    await generated("curve_create", {"name": "TestCurve", "kind": "bezier"})
                                args = {"name": {
                                    "object": "TestObject", "mesh": "TestMesh", "boolean": "TestObject",
                                    "modifier": "TestObject", "architect": "TestRoom_floor", "material": "TestObject",
                                    "uv": "TestObject", "geometry": "TestObject", "lighting": "TestLight",
                                    "camera": "TestCamera", "animation": "TestObject", "rigging": "TestRig",
                                    "sculpt": "TestObject", "curve": "TestCurve", "physics": "TestObject",
                                    "render": "TestObject", "compositor": "TestComposite",
                                    "sequencer": "TestStrip", "file": str(Path(home) / "test.blend"),
                                    "asset": str(temp_asset), "workflow": "DeleteCheckpoint",
                                }.get(domain, {})}
                            elif action == "backup":
                                args = {"path": str(Path(home) / "backups"), "name": f"{domain}-backup"}
                            if name == "physics_apply":
                                await generated("physics_create", {"name": "TestObject", "kind": "rigid"})
                            if name in {"curve_apply", "curve_configure", "curve_query"}:
                                await generated("curve_create", {"name": "TestCurve", "kind": "bezier"})
                            if name == "compositor_configure":
                                await generated("compositor_create", {"name": "TestComposite", "node_type": "CompositorNodeBrightContrast"})
                            if name == "compositor_apply":
                                await generated("compositor_create", {"name": "TestComposite", "node_type": "CompositorNodeBrightContrast"})
                            if name == "sequencer_apply":
                                await generated("sequencer_create", {"name": "TestStrip", "kind": "color", "start": 1, "end": 10})
                            if name == "asset_edit":
                                await generated("asset_create", {"root": str(Path(home) / "assets"), "name": "Oak", "path": str(Path(home) / "assets" / "Oak.png"), "tags": ["wood"]})
                            if name in {"asset_apply", "asset_configure"}:
                                await generated("asset_create", {"root": str(Path(home) / "assets"), "name": "Oak", "path": str(Path(home) / "assets" / "Oak.png"), "tags": ["wood"]})
                                temp_asset.write_bytes(b"\x89PNG\r\n\x1a\n")
                            if name == "workflow_query":
                                await generated("workflow_backup", {"path": str(Path(home) / "checkpoints"), "name": "DeleteCheckpoint"})
                            await generated(name, args)

                    self.assertEqual(failures, [], "\n".join(f"{name}: {error}" for name, error in failures))
            finally:
                host.terminate()
                host.wait()


if __name__ == "__main__":
    unittest.main()
