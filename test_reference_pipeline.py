"""Live iterative reference reconstruction test."""
import asyncio
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


ROOT = Path(__file__).resolve().parent


class ReferencePipelineTests(unittest.IsolatedAsyncioTestCase):
    async def test_reference_scene_iteration(self):
        references = ROOT / "References"
        references.mkdir(exist_ok=True)
        source = references / "Bedroom-Demo.png"
        shutil.copyfile(ROOT / "Bedroom-Demo.png", source)
        with tempfile.TemporaryDirectory() as home:
            env = dict(os.environ, HOME=home, USERPROFILE=home)
            loop = "import bpy; bpy.data.objects['Cube'].hide_render=True; import time\nfor i in range(2400):\n poll('blender',dispatch)\n time.sleep(.05)"
            bootstrap = "import runpy; g=runpy.run_path(" + repr(str(ROOT / "blender_host.py")) + "); exec(" + repr(loop) + ",g)"
            host = subprocess.Popen(["blender", "-b", "--factory-startup", "--python-expr", bootstrap], env=env)
            try:
                params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], env=env)
                async with stdio_client(params) as streams, ClientSession(*streams) as client:
                    await client.initialize()
                    result = await client.call_tool(
                        "reference_scene",
                        {
                            "host": "blender",
                            "reference_filename": source.name,
                            "passes": 1,
                            "long_edge": 256,
                        },
                    )
                    self.assertFalse(result.isError)
                    envelope = json.loads(result.content[0].text)
                    self.assertTrue(envelope["ok"], envelope)
                    report = json.loads(envelope["data"][2])
                    print("REFERENCE_METRICS", report["history"][0]["metrics"])
                    self.assertEqual(len(report["history"]), 1)
                    self.assertIn("rmse", report["history"][0]["metrics"])
                    self.assertGreater(report["history"][0]["metrics"]["similarity_percent"], 0)
            finally:
                host.terminate()
                host.wait()
                source.unlink(missing_ok=True)
                if references.exists() and not any(references.iterdir()):
                    references.rmdir()


if __name__ == "__main__":
    unittest.main()
