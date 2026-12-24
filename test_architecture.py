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

