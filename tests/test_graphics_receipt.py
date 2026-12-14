import json
from pathlib import Path
import tempfile
import unittest
from scripts.graphics_smoke_server import extract, publish

class GraphicsReceiptTests(unittest.TestCase):
    def test_pending_never_publishes_completion(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            for body in (b"PENDING", b"", b'{"receipt":{"status":"PENDING","observations":[]},"html":"pending"}'):
                with self.subTest(body=body):
                    with self.assertRaises(ValueError):
                        publish(path, body)
                    self.assertFalse(path.exists())

    def test_terminal_receipts_are_preserved_including_failure(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "receipt.json"
            for state in ("PASS", "FAIL"):
                obj = {"receipt":{"status":state,"observations":[]},"html":"<html>done</html>"}
                body = json.dumps(obj).encode()
                publish(path, body)
                self.assertEqual(extract(path.read_bytes()), obj)
                self.assertFalse(path.with_suffix(".tmp").exists())

    def test_invalid_shape_refused(self):
        for obj in ([], {"receipt":{},"html":"x"},
                    {"receipt":{"status":"PASS","observations":{}},"html":"x"},
                    {"receipt":{"status":"PASS","observations":[]},"html":""}):
            with self.subTest(obj=obj):
                with self.assertRaises(ValueError):
                    extract(json.dumps(obj).encode())
