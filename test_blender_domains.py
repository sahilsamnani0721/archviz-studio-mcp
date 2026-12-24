"""Live Blender tests for specialized generated domain operations."""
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


class BlenderDomainTests(unittest.IsolatedAsyncioTestCase):
    async def test_specialized_domains(self):
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, USERPROFILE=home)
            loop = "import bpy; bpy.data.objects['Cube'].hide_render=True; import time\nfor i in range(2400):\n poll('blender',dispatch)\n time.sleep(.05)"
            bootstrap = "import runpy; g=runpy.run_path(" + repr(str(ROOT / "blender_host.py")) + "); exec(" + repr(loop) + ",g)"
            host = subprocess.Popen(["blender", "-b", "--factory-startup", "--python-expr", bootstrap], env=env)
            try:
                params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], env=env)
                async with stdio_client(params) as streams, ClientSession(*streams) as client:
                    await client.initialize()
                    tools = {tool.name for tool in (await client.list_tools()).tools}
                    self.assertGreaterEqual(len(tools), 286)

                    async def call(name, args):
                        result = await client.call_tool(name, {"host": "blender", "args": args})
                        if result.isError:
                            raise AssertionError(result.content[0].text)
                        envelope = json.loads(result.content[0].text)
                        if not envelope["ok"]:
                            raise AssertionError(envelope["error"])
                        return envelope["data"]

                    await call("object_create", {"name": "DomainCube", "shape": "cube", "dimensions": [2, 3, 4]})
                    await call("mesh_create", {"name": "DomainMesh", "shape": "cylinder", "vertices": None})
                    await call("object_create", {"name": "BooleanCutter", "shape": "cube", "location": [0, 0, 1]})
                    await call("object_create", {"name": "BooleanTarget", "shape": "cube"})
                    await call("boolean_create", {"name": "BooleanTarget", "target": "BooleanCutter", "operation": "DIFFERENCE"})
                    await call("object_create", {"name": "ModifierTarget", "shape": "cube"})
                    await call("modifier_create", {"name": "ModifierTarget", "type": "BEVEL", "settings": {"width": .1}})
                    await call("architect_create", {"name": "Room", "template": "room", "dimensions": [4, 5, 3]})
                    await call("material_create", {"name": "Wood", "preset": "wood"})
                    await call("object_create", {"name": "UVTarget", "shape": "cube"})
                    await call("uv_create", {"name": "UVTarget", "uv_name": "UVMap"})
                    await call("object_create", {"name": "GeometryTarget", "shape": "cube"})
                    await call("geometry_create", {"name": "GeometryTarget", "group": "ScatterGroup"})
                    await call("lighting_create", {"name": "Key", "type": "AREA", "energy": 400})
                    await call("camera_create", {"name": "Camera", "lens": 35})
                    await call("object_create", {"name": "AnimationTarget", "shape": "cube"})
                    await call("animation_create", {"name": "AnimationTarget", "frame": 1, "location": [1, 0, 0]})
                    await call("rigging_create", {"name": "Rig", "human": True})
                    await call("object_create", {"name": "SculptTarget", "shape": "sphere"})
                    await call("sculpt_create", {"name": "SculptTarget"})
                    await call("curve_create", {"name": "Bezier", "kind": "bezier"})
                    await call("object_create", {"name": "PhysicsTarget", "shape": "cube"})
                    await call("physics_create", {"name": "PhysicsTarget", "kind": "rigid"})
                    await call("render_create", {"engine": "BLENDER_EEVEE", "width": 64, "height": 64, "samples": 8})
                    await call("compositor_create", {"name": "Composite", "node_type": "CompositorNodeRLayers"})
                    await call("sequencer_create", {"name": "ColorStrip", "kind": "color", "start": 1, "end": 10})
                    await call("file_create", {"path": str(Path(home) / "domain.blend")})
                    await call("asset_create", {"root": str(Path(home) / "assets"), "name": "Oak", "tags": ["wood"]})
                    await call("workflow_create", {"kind": "plan", "steps": ["blockout", "materials", "lighting"]})
                    await call("scene_create", {"name": "DomainCollection", "kind": "collection"})

                    await call("object_edit", {"name": "DomainCube", "location": [2, 0, 0]})
                    await call("mesh_edit", {"name": "DomainMesh", "operation": "bevel", "offset": .05, "segments": 2})
                    await call("object_query", {"name": "DomainCube"})
                    await call("mesh_validate", {"name": "DomainMesh"})
                    await call("scene_list", {"type": "MESH"})
                    await call("render_get_info", {})
                    await call("asset_list", {"root": str(Path(home) / "assets")})
                    await call("workflow_backup", {"path": str(Path(home) / "checkpoints"), "name": "DomainCheckpoint"})
                    await call("file_export", {"path": str(Path(home) / "domain.obj")})
            finally:
                host.terminate()
                host.wait()


if __name__ == "__main__":
    unittest.main()
