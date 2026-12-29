"""The saved Home Assistant token must only ever go to the saved address."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

import settings

SAVED = {"ha_url": "http://ha.example.test:8123", "ha_token": "saved-secret-token"}


class FakeResponse:
    def raise_for_status(self):
        pass

    def json(self):
        return [{"entity_id": "weather.home", "attributes": {"friendly_name": "Home"}}]


class HATokenTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        password = Path(self.tmp.name) / "admin-password"
        password.write_text("test-password")
        self.calls = []
        test = self

        class FakeClient:
            def __init__(self, **kwargs):
                self.headers = kwargs.get("headers", {})

            async def __aenter__(self):
                return self

            async def __aexit__(self, *exc):
                return False

            async def get(self, url):
                test.calls.append((url, self.headers.get("Authorization")))
                return FakeResponse()

        self.patches = [
            patch.object(settings, "PASSWORD", password),
            patch.object(settings, "load_settings", return_value=dict(SAVED)),
            patch.object(settings, "save_settings"),
            patch.object(settings.httpx, "AsyncClient", FakeClient),
        ]
        for p in self.patches:
            p.start()
        app = FastAPI()
        app.include_router(settings.router)
        self.client = TestClient(app)

    def tearDown(self):
        for p in reversed(self.patches):
            p.stop()
        self.tmp.cleanup()

    def post(self, path, body):
        return self.client.post(path, json=body, auth=("admin", "test-password"),
                                headers={"X-PaperHome-CSRF": settings.CSRF})

    def test_saved_token_refused_for_other_address(self):
        for path in ("/settings/api/ha/test", "/settings/api/ha/save"):
            response = self.post(path, {"ha_url": "http://attacker.example.test"})
            self.assertEqual(response.status_code, 400, path)
        self.assertEqual(self.calls, [])

    def test_saved_token_used_for_saved_address(self):
        response = self.post("/settings/api/ha/test", {"ha_url": SAVED["ha_url"] + "/"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.calls, [(SAVED["ha_url"] + "/api/states", "Bearer saved-secret-token")])

    def test_new_token_may_target_new_address(self):
        response = self.post("/settings/api/ha/test",
                             {"ha_url": "http://new-ha.example.test:8123", "ha_token": "new-token"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(self.calls, [("http://new-ha.example.test:8123/api/states", "Bearer new-token")])


if __name__ == "__main__":
    unittest.main()
