import http.client
import threading
import unittest
from http.server import HTTPServer
from jarvis.server import Handler, HOST, PORT, ORIGIN

class ServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer((HOST, 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join()
    def request(self, method, path, headers=None, body=None):
        conn = http.client.HTTPConnection(HOST, self.server.server_port, timeout=3)
        try:
            conn.request(method, path, body, headers or {})
            r = conn.getresponse()
            return r.status, r.read()
        finally:
            conn.close()
    def test_host_and_origin(self):
        self.assertEqual(self.request("GET", "/")[0], 403)
        headers = {"Host":f"{HOST}:{PORT}", "Origin":"https://other.example", "X-Jarvis":"1"}
        self.assertEqual(self.request("POST", "/api/chat", headers, b"{}")[0],403)
    def test_allowlist(self):
        headers = {"Host":f"{HOST}:{PORT}"}
        self.assertEqual(self.request("GET", "/")[0],403)
        self.assertEqual(self.request("GET", "/", headers)[0],200)
        self.assertEqual(self.request("GET", "/../personalities/butler.txt", headers)[0],404)
    def test_body_limit(self):
        headers = {"Host":f"{HOST}:{PORT}", "Origin":ORIGIN, "X-Jarvis":"1"}
        self.assertEqual(self.request("POST", "/api/chat", headers, b"x"*8193)[0],413)

    def test_profile_opt_in_applies_to_every_chat_route(self):
        import json
        from unittest.mock import patch
        from jarvis import runtime as rt
        headers = {"Host":f"{HOST}:{PORT}", "Origin":ORIGIN, "X-Jarvis":"1"}
        data = {"id":"00000000-0000-4000-8000-000000000005", "text":"Hello"}
        with patch.object(rt, "ALLOW_UNHINGED",False), patch.object(rt,"api") as api:
            status,body = self.request("GET","/api/profiles",headers)
            self.assertEqual(status,200)
            self.assertFalse(json.loads(body)["unhinged"])
            self.assertTrue(json.loads(body)["opt_in_required"])
            for route in ("/api/stream","/api/chat","/api/compare"):
                obj = dict(data) if route.endswith("compare") else dict(data,profile="unhinged")
                self.assertEqual(self.request("POST",route,headers,json.dumps(obj))[0],503)
            api.assert_not_called()
        with patch.object(rt, "ALLOW_UNHINGED", True), patch.object(rt, "api", return_value={"models":[]}):
            info = json.loads(self.request("GET", "/api/profiles", headers)[1])
            self.assertFalse(info["opt_in_required"])
            self.assertFalse(info["unhinged"])
            self.assertIn("Local model missing", info["reason"])

    def test_compare_requires_same_origin_and_releases_inference_slot(self):
        import json
        from unittest.mock import patch
        from jarvis import ghost
        headers = {"Host":f"{HOST}:{PORT}", "Origin":ORIGIN, "X-Jarvis":"1"}
        key="00000000-0000-4000-8000-000000000005"
        data=json.dumps({"id":key,"text":"Hello","persona":"australian"})
        with patch.object(ghost,"compare",return_value={"results":[]}) as pair:
            bad=dict(headers,Origin="https://other.example")
            self.assertEqual(self.request("POST","/api/compare",bad,data)[0],403)
            self.assertIsNotNone(ghost.acquire(key))
            try:
                self.assertEqual(self.request("POST","/api/compare",headers,data)[0],409)
            finally:
                ghost.release(key)
            self.assertEqual(self.request("POST","/api/compare",headers,data)[0],200)
            pair.assert_called_once()
            self.assertEqual(pair.call_args.args[0]["persona"],"australian")
            self.assertFalse(ghost.cancel(key))

    def test_studio_is_gated_serial_and_never_invokes_operations(self):
        import json
        import uuid
        from unittest.mock import patch
        from jarvis import ghost, live_studio, runtime as rt
        headers = {"Host":f"{HOST}:{PORT}", "Origin":ORIGIN, "X-Jarvis":"1"}
        obj = {"id":str(uuid.uuid4()), "text":"The paperless office requires printed proof."}
        def request(data, h=headers):
            return self.request("POST", "/api/studio", h, json.dumps(data))
        self.assertEqual(request(obj, dict(headers, Origin="null"))[0], 403)
        self.assertEqual(request(dict(obj, capability="browser"))[0], 400)
        with patch.object(rt, "ALLOW_UNHINGED", False):
            self.assertEqual(request(dict(obj, employee="unhinged"))[0], 503)
        self.assertIsNotNone(ghost.acquire(obj["id"]))
        try:
            self.assertEqual(request(obj)[0], 409)
        finally:
            ghost.release(obj["id"])
        with patch.object(rt, "model_identity", return_value="digest"), patch.object(
                live_studio, "draw", side_effect=["Print the whole manual.", "We're out of trees."]):
            status, body = request(obj)
        self.assertEqual(status, 200)
        self.assertEqual([json.loads(row)["type"] for row in body.splitlines()], ["scene","scene","done"])
        self.assertFalse(ghost.cancel(obj["id"]))
