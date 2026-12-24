import unittest,asyncio,base64
from unittest.mock import patch
import server,reference_pipeline as ref,library as lib

class ReferenceTests(unittest.TestCase):
    def test_attachment(self):
        image=base64.b64encode((ref.ROOT/"Bedroom-Demo.png").read_bytes()).decode()
        with patch.object(lib,"fetch",side_effect=AssertionError("Unexpected network")):
            data=asyncio.run(server.invoke("inspect_reference",dict(image_base64=image)))
        self.assertTrue(data["ok"])
        self.assertNotIn("preview",data["data"])
        self.assertIn("Linen",data["data"]["palette"])
    def test_sandbox(self):
        with self.assertRaises(ValueError):ref.read_photo("../demo.png","")
        with self.assertRaises(ValueError):lib.key("../demo")
    def test_licence(self):
        self.assertTrue(lib.flags(dict(licence="CC-BY-NC"))["review"])
        self.assertTrue(lib.flags(dict(licence="CC-BY"))["credit"])
        self.assertFalse(lib.flags(dict(licence="CC0"))["review"])
    def test_input(self):
        self.assertFalse(asyncio.run(server.invoke("build_reference",{"sections":"four"}))["ok"])
    def test_no_network_dry_run(self):
        with patch.object(server,"request",return_value={"tool":"build_reference"}) as req, patch.object(ref,"online",side_effect=AssertionError):
            with patch.dict("os.environ",{}),patch("pathlib.Path.exists",return_value=True):
                result=asyncio.run(server.invoke("build_reference",dict(dry_run=True,online=True,image_base64="private")))
            self.assertTrue(result["ok"])
            self.assertEqual(req.call_args.args[2]["image_base64"],"")

