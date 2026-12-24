import asyncio
import json
import os
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from security import AuthManager, rotate_token


ROOT = Path(__file__).resolve().parent


class ArchitectureTests(unittest.TestCase):
    def test_hmac_replay_and_tamper(self):
        with tempfile.TemporaryDirectory() as directory:
            os.environ["ARCHVIZ_BRIDGE"] = directory
            rotate_token()
            sender = AuthManager()
            receiver = AuthManager()
            message = sender.sign({"value": 1}, sequence=1, nonce="nonce")
            self.assertEqual(receiver.verify(message), {"value": 1})
            with self.assertRaises(PermissionError):
                receiver.verify(message)
            tampered = sender.sign({"value": 2}, sequence=2, nonce="other")
            tampered["payload"]["value"] = 3
            with self.assertRaises(PermissionError):
                receiver.verify(tampered)

    def test_authenticated_bridge_round_trip(self):
        with tempfile.TemporaryDirectory() as directory:
            os.environ["ARCHVIZ_BRIDGE"] = directory
            rotate_token()
            import bridge

            bridge._auth = AuthManager()
            bridge._host_auths.clear()
            output = []
            thread = threading.Thread(
                target=lambda: output.append(
                    bridge.request("blender", "echo", {"value": 7}, 2)
                )
            )
            thread.start()
            time.sleep(0.1)
            bridge.poll("blender", lambda action, payload: payload)
            thread.join(3)
            self.assertEqual(output, [{"value": 7}])

    def test_execution_queue(self):
        from execution import ExecutionQueue

        queue = ExecutionQueue()
        queue.submit("echo", {"value": 1})
        self.assertEqual(queue.drain(lambda action, payload: payload), [{"result": {"value": 1}}])

    def test_crash_recovery(self):
        with tempfile.TemporaryDirectory() as directory:
            os.environ["ARCHVIZ_BRIDGE"] = directory
            rotate_token()
            import bridge

            bridge._host_auths.clear()
            host_auth = AuthManager()
            message = host_auth.sign(
                {"action": "echo", "payload": {"value": 9}, "expires": time.time() + 30},
                sequence=1,
                nonce="recovery",
            )
            active = bridge.folder("blender") / "recovery.active"
            active.write_text(json.dumps(message))
            old = time.time() - 10
            os.utime(active, (old, old))
            bridge.poll("blender", lambda action, payload: payload)
            self.assertTrue((bridge.folder("blender") / "recovery.reply").exists())

    def test_concurrent_render_queue(self):
        from execution import ExecutionQueue

        queue = ExecutionQueue()
        queue.submit("render", {"value": 1})
        queue.submit("echo", {"value": 2})
        rendered = []

        def dispatch(action, payload):
            rendered.append(action)
            return payload

        self.assertEqual(queue.drain(dispatch, max_jobs=1), [{"result": {"value": 1}}])
        self.assertEqual(queue.drain(dispatch, max_jobs=1), [{"result": {"value": 2}}])
        self.assertEqual(rendered, ["render", "echo"])

    def test_registry_and_generated_tool(self):
        import domain_tools
        import server

        self.assertGreaterEqual(len(server.registry.capabilities()), 250)
        self.assertTrue(server.estimate_lens(1000, 600, [0, 300], [1000, 300])["ok"])
        original = domain_tools.request
        try:
            domain_tools.request = lambda host, action, payload, timeout: {
                "host": host,
                "action": action,
                "payload": payload,
            }
            fn = server.app._tool_manager._tools["scene_get_info"].fn
            result = fn("blender", {})
            self.assertTrue(result["ok"])
            self.assertEqual(result["data"]["payload"]["op"], "scene_get_info")
            generated = [
                name for name in server.app._tool_manager._tools
                if name.split("_", 1)[0] in domain_tools.DOMAINS
            ]
            self.assertEqual(len(generated), 264)
            for name in generated:
                result = server.app._tool_manager._tools[name].fn("blender", {})
                self.assertTrue(result["ok"], name)
                self.assertEqual(result["data"]["payload"]["op"], name)
        finally:
            domain_tools.request = original

    def test_blender_domain_dispatch(self):
        from domain_dispatch import blender_domain

        scene = types.SimpleNamespace(
            name="Test",
            objects=[],
            render=types.SimpleNamespace(engine="CYCLES"),
            unit_settings=types.SimpleNamespace(system="METRIC"),
        )
        fake_bpy = types.SimpleNamespace(
            context=types.SimpleNamespace(scene=scene, object=None),
            data=types.SimpleNamespace(collections=[], materials=[], images=[]),
        )
        original = sys.modules.get("bpy")
        sys.modules["bpy"] = fake_bpy
        try:
            self.assertEqual(
                blender_domain({"op": "scene_get_info", "args": {}})["scene"], "Test"
            )
            self.assertEqual(blender_domain({"op": "scene_list", "args": {}})["objects"], [])
        finally:
            if original is None:
                sys.modules.pop("bpy", None)
            else:
                sys.modules["bpy"] = original



class MCPIntegrationTests(unittest.IsolatedAsyncioTestCase):
    async def test_stdio_discovery_and_structured_call(self):
        with tempfile.TemporaryDirectory() as directory:
            env = dict(os.environ, ARCHVIZ_BRIDGE=directory)
            params = StdioServerParameters(command=sys.executable, args=[str(ROOT / "server.py")], env=env)
            async with stdio_client(params) as streams, ClientSession(*streams) as client:
                await client.initialize()
                tools = await client.list_tools()
                self.assertGreaterEqual(len(tools.tools), 250)
                result = await client.call_tool(
                    "estimate_lens",
                    {
                        "width": 1000,
                        "height": 600,
                        "vp_left": [0, 300],
                        "vp_right": [1000, 300],
                    },
                )
                self.assertFalse(result.isError)
                envelope = json.loads(result.content[0].text)
                self.assertTrue(envelope["ok"])
                self.assertEqual(envelope["data"], 18.0)


if __name__ == "__main__":
    unittest.main()
