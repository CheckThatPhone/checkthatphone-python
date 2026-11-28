"""The client against a real HTTP server on 127.0.0.1.

The other tests replace urlopen. These go through urllib for real, so they
cover what a stand-in cannot: real response headers, a GET with no body, the
path as the server receives it, and error responses read off a socket. The
server answers with the API's own examples; nothing leaves this machine.
"""

import json
import threading
import unittest
import urllib.parse
from http.server import BaseHTTPRequestHandler, HTTPServer

from checkthatphone import CheckThatPhone, CheckThatPhoneError

from helpers import FIXTURES, example

REQUEST_ID = "req_3f9c2a71b04e4d5a9c1e"
KEY = "ctp_live_local"
KNOWN_CHECKS = {"litigator", "landline_sms", "dnc_state", "dnc_complainer"}


class Handler(BaseHTTPRequestHandler):
    seen = []

    def log_message(self, *args):  # keep the test output quiet
        pass

    def _send(self, status, body, headers=None, content_type="application/json; charset=utf-8"):
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("X-Api-Version", "2")
        for name, value in (headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(raw)

    def _problem(self, status, code, title, detail=None, headers=None):
        body = {"type": "about:blank", "title": title, "status": status, "code": code}
        if detail:
            body["detail"] = detail
        self._send(status, body, headers, "application/problem+json; charset=utf-8")

    def _record(self, body=None):
        Handler.seen.append(
            {
                "method": self.command,
                "path": self.path,
                "auth": self.headers.get("Authorization"),
                "agent": self.headers.get("User-Agent"),
                "content_type": self.headers.get("Content-Type"),
                "body": body,
            }
        )

    def do_GET(self):
        self._record()
        if self.headers.get("Authorization") != f"Bearer {KEY}":
            return self._problem(401, "unauthorized", "Unauthorized", "The API key is missing, malformed, invalid or revoked.")
        if self.path.startswith("/v2/number-info/"):
            return self._send(200, FIXTURES["number_info_example"]["response"], {"X-Credits-Used": "0"})
        self._send(404, {"error": "Not Found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = json.loads(self.rfile.read(length) or b"{}")
        self._record(body)
        rid = {"X-Request-Id": REQUEST_ID}
        if self.path != "/v2/lookup":
            return self._send(404, {"error": "Not Found"})
        for name in body.get("checks") or []:
            if name not in KNOWN_CHECKS:
                return self._problem(400, "unknown_check", "Unknown check", f'"{name}" is not a check.', rid)
        if body["phone"] == "2125550199":
            return self._problem(429, "rate_limited", "Rate limit exceeded", "Space out requests.", {"Retry-After": "60", **rid})
        for item in FIXTURES["lookup_examples"]:
            if item["request"]["phone"] == body["phone"]:
                return self._send(200, item["response"], {"X-Credits-Used": "0", **rid})
        self._send(200, example("mobile")["response"], {"X-Credits-Used": "0", **rid})


class LocalServerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = HTTPServer(("127.0.0.1", 0), Handler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base_url = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=5)

    def setUp(self):
        Handler.seen.clear()
        self.client = CheckThatPhone(KEY, base_url=self.base_url, timeout=5)

    def test_lookup(self):
        item = example("litigator")
        result = self.client.lookup(item["request"]["phone"], checks=item["request"]["checks"])
        self.assertEqual(result.data, item["response"])
        self.assertEqual(result.credits_used, 0)
        self.assertEqual(result.request_id, REQUEST_ID)
        seen = Handler.seen[-1]
        self.assertEqual((seen["method"], seen["path"]), ("POST", "/v2/lookup"))
        self.assertEqual(seen["body"], item["request"])
        self.assertEqual(seen["auth"], f"Bearer {KEY}")
        self.assertEqual(seen["content_type"], "application/json")
        self.assertTrue(seen["agent"].startswith("checkthatphone-python/"))

    def test_number_info(self):
        result = self.client.number_info("+1 (416) 555-0100")
        self.assertEqual(result.data, FIXTURES["number_info_example"]["response"])
        self.assertIsNone(result.request_id)
        seen = Handler.seen[-1]
        self.assertEqual(seen["method"], "GET")
        self.assertIsNone(seen["content_type"])
        # The server gets one path segment that decodes back to what was passed.
        self.assertEqual(seen["path"], "/v2/number-info/%2B1%20%28416%29%20555-0100")
        self.assertEqual(urllib.parse.unquote(seen["path"].rsplit("/", 1)[1]), "+1 (416) 555-0100")

    def test_problem_with_headers(self):
        with self.assertRaises(CheckThatPhoneError) as ctx:
            self.client.lookup("2125550199")
        err = ctx.exception
        self.assertEqual((err.status, err.code, err.title), (429, "rate_limited", "Rate limit exceeded"))
        self.assertEqual(err.detail, "Space out requests.")
        self.assertEqual(err.retry_after, 60)
        self.assertEqual(err.request_id, REQUEST_ID)
        self.assertTrue(err.retryable)

    def test_unknown_check(self):
        with self.assertRaises(CheckThatPhoneError) as ctx:
            self.client.lookup("2125550100", checks=["litigater"])
        self.assertEqual((ctx.exception.status, ctx.exception.code), (400, "unknown_check"))

    def test_wrong_key_on_number_info(self):
        client = CheckThatPhone("ctp_live_wrong", base_url=self.base_url, timeout=5)
        with self.assertRaises(CheckThatPhoneError) as ctx:
            client.number_info("4165550100")
        self.assertEqual((ctx.exception.status, ctx.exception.code), (401, "unauthorized"))
        self.assertIsNone(ctx.exception.request_id)


if __name__ == "__main__":
    unittest.main()
