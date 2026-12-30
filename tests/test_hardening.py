"""Frame protection, package-host CORS and feed limits (audit items L1-L3)."""
import json
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.request import urlopen

import httpx
from fastapi.testclient import TestClient

import guest
import server
from deploy import panel_host


class FrameProtectionTest(unittest.TestCase):
    def test_every_response_refuses_framing(self):
        client = TestClient(server.app)
        for path in ("/health", "/settings/", "/display/1.png"):
            response = client.get(path)
            self.assertEqual(response.headers["x-frame-options"], "DENY", path)
            self.assertIn("frame-ancestors 'none'", response.headers["content-security-policy"], path)
            self.assertEqual(response.headers["x-content-type-options"], "nosniff", path)


class PanelHostCorsTest(unittest.TestCase):
    def serve(self, rollout):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        root = Path(folder.name)
        (root / "sssp_config.xml").write_text("<widget/>")
        control = root / "rollout.json"
        control.write_text(json.dumps(rollout))
        patches = [patch.object(panel_host, "ROOT", root), patch.object(panel_host, "CONTROL", control),
                   patch.object(panel_host.Panel, "log_message", lambda *a: None)]
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        httpd = ThreadingHTTPServer(("127.0.0.1", 0), panel_host.Panel)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return f"http://127.0.0.1:{httpd.server_address[1]}/sssp_config.xml"

    def test_displays_get_cors_others_do_not(self):
        url = self.serve({"127.0.0.1": "stable"})
        with urlopen(url) as reply:
            self.assertEqual(reply.headers["Access-Control-Allow-Origin"], "*")
        url = self.serve({"192.0.2.41": "stable"})
        with urlopen(url) as reply:
            self.assertIsNone(reply.headers["Access-Control-Allow-Origin"])
            self.assertEqual(reply.headers["Cache-Control"], "no-store")


class FeedLimitTest(unittest.TestCase):
    def transport(self, handler):
        real = httpx.Client

        def client(**kwargs):
            return real(transport=httpx.MockTransport(handler), **kwargs)
        return patch.object(guest.httpx, "Client", client)

    def test_small_feed_is_returned(self):
        with self.transport(lambda request: httpx.Response(200, content=b"<rss/>")):
            self.assertEqual(guest.fetch_feed("https://feeds.example/rss"), b"<rss/>")

    def test_large_feed_is_refused(self):
        with self.transport(lambda request: httpx.Response(200, content=b"x" * 50)):
            with self.assertRaises(httpx.HTTPError):
                guest.fetch_feed("https://feeds.example/rss", limit=10)

    def test_same_host_redirect_is_followed(self):
        def handler(request):
            if request.url.path == "/old":
                return httpx.Response(301, headers={"Location": "https://feeds.example/new"})
            return httpx.Response(200, content=b"<rss/>")
        with self.transport(handler):
            self.assertEqual(guest.fetch_feed("https://feeds.example/old"), b"<rss/>")

    def test_cross_host_redirect_is_refused(self):
        handler = lambda request: httpx.Response(302, headers={"Location": "https://elsewhere.example/rss"})
        with self.transport(handler):
            with self.assertRaises(httpx.HTTPError):
                guest.fetch_feed("https://feeds.example/rss")


if __name__ == "__main__":
    unittest.main()
