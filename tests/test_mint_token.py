import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import patch

from app.api import riot_api


class AuthHandler(BaseHTTPRequestHandler):
    def do_POST(self):
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        body = json.dumps({
            "type": "response",
            "response": {"parameters": {"uri": "http://localhost/redirect#access_token=TOKEN&x=1"}},
        }).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Set-Cookie", "ssid=NEW; Path=/; HttpOnly")
        self.send_header("Set-Cookie", "unrelated=1; Path=/")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *args):
        pass


class MintTokenTest(unittest.TestCase):
    def setUp(self):
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), AuthHandler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}/api/v1/authorization"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()

    def test_rotated_ssid_is_kept(self):
        sso = {"ssid": "OLD", "tdid": "T"}
        with patch.object(riot_api, "RSO_AUTHORIZE_URL", self.url):
            token = riot_api.mint_access_token(sso)
        self.assertEqual(token, "TOKEN")
        self.assertEqual(sso, {"ssid": "NEW", "tdid": "T"})


if __name__ == "__main__":
    unittest.main()
