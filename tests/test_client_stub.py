"""Client tests against a local stub server.

No GoHighLevel account is needed: the stub speaks the same JSON shapes, which
is enough to prove pagination, error translation and retries work.
"""

import json
import os
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from urllib.parse import parse_qs, urlparse

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from gohighlevel_app.client import GHLAPIError, GHLClient  # noqa: E402


class StubHandler(BaseHTTPRequestHandler):
    flaky_hits = 0

    def log_message(self, *args):
        pass

    def _send(self, code, payload):
        body = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = urlparse(self.path).path
        if path == "/contacts/":
            query = parse_qs(urlparse(self.path).query)
            after = query.get("startAfter", [None])[0]
            if after is None:
                self._send(
                    200,
                    {
                        "contacts": [{"id": "c1"}, {"id": "c2"}],
                        "meta": {
                            "total": 3,
                            "startAfter": 1000,
                            "startAfterId": "c2",
                            "nextPageUrl": "/next",
                        },
                    },
                )
            else:
                self._send(200, {"contacts": [{"id": "c3"}], "meta": {"total": 3}})
        elif path == "/contacts/missing":
            self._send(404, {"message": "not found"})
        elif path == "/contacts/flaky":
            type(self).flaky_hits += 1
            if type(self).flaky_hits < 3:
                self._send(500, {"message": "boom"})
            else:
                self._send(200, {"contact": {"id": "flaky"}})
        else:
            self._send(404, {})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        self._send(200, {"contact": {"id": "new-1"}})

    def do_PUT(self):
        length = int(self.headers.get("Content-Length", 0))
        self.rfile.read(length)
        self._send(200, {"succeeded": True, "contact": {"id": self.path.rsplit("/", 1)[-1]}})


class StubServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), StubHandler)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def client(self):
        return GHLClient("test-token", base_url=self.base)

    def test_pagination_walks_every_page(self):
        ids = [contact["id"] for contact in self.client().iter_contacts("loc1")]
        self.assertEqual(ids, ["c1", "c2", "c3"])

    def test_missing_contact_raises_with_status(self):
        with self.assertRaises(GHLAPIError) as ctx:
            self.client().get_contact("missing")
        self.assertEqual(ctx.exception.status, 404)

    def test_server_errors_are_retried(self):
        StubHandler.flaky_hits = 0
        with mock.patch("gohighlevel_app.client.time.sleep", return_value=None):
            contact = self.client().get_contact("flaky")
        self.assertEqual(contact["id"], "flaky")
        self.assertEqual(StubHandler.flaky_hits, 3)

    def test_empty_token_is_rejected_immediately(self):
        with self.assertRaises(GHLAPIError):
            GHLClient("")

    def test_create_and_update_return_the_contact(self):
        created = self.client().create_contact({"firstName": "A", "locationId": "loc1"})
        self.assertEqual(created["id"], "new-1")
        updated = self.client().update_contact("c9", {"firstName": "B"})
        self.assertEqual(updated["id"], "c9")


if __name__ == "__main__":
    unittest.main(verbosity=2)
