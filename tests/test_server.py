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
