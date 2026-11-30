import os
import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.auth import TokenAuthMiddleware, assert_safe_configuration

TOKEN = "a-sufficiently-long-test-token"


def make_client():
    app = FastAPI()
    app.add_middleware(TokenAuthMiddleware)

    @app.get("/api/secret")
    async def secret():
        return {"ok": True}

    @app.get("/health")
    async def health():
        return {"status": "healthy"}

    @app.get("/v1/models")
    async def models():
        return {"data": []}

    return TestClient(app)


class AuthMiddlewareTests(unittest.TestCase):
    def test_api_requires_token_when_configured(self):
        with patch.dict(os.environ, {"ODYSSEUS_ADMIN_TOKEN": TOKEN}):
            client = make_client()
            self.assertEqual(client.get("/api/secret").status_code, 401)
            self.assertEqual(
                client.get("/api/secret", headers={"Authorization": "Bearer wrong"}).status_code, 401
            )
            self.assertEqual(
                client.get("/api/secret", headers={"Authorization": f"Bearer {TOKEN}"}).status_code, 200
            )
            self.assertEqual(
                client.get("/api/secret", headers={"X-ODYSSEUS-Token": TOKEN}).status_code, 200
            )

    def test_public_paths_stay_open(self):
        with patch.dict(os.environ, {"ODYSSEUS_ADMIN_TOKEN": TOKEN}):
            client = make_client()
            self.assertEqual(client.get("/health").status_code, 200)
            self.assertEqual(client.get("/v1/models").status_code, 200)

    def test_no_token_means_open_on_loopback(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(make_client().get("/api/secret").status_code, 200)


class StartupGuardTests(unittest.TestCase):
    def test_non_loopback_without_token_is_refused(self):
        with patch.dict(os.environ, {"ODYSSEUS_HOST": "0.0.0.0"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "ODYSSEUS_ADMIN_TOKEN"):
                assert_safe_configuration()

    def test_non_loopback_with_token_is_allowed(self):
        env = {"ODYSSEUS_HOST": "0.0.0.0", "ODYSSEUS_ADMIN_TOKEN": TOKEN}
        with patch.dict(os.environ, env, clear=True):
            assert_safe_configuration()

    def test_short_token_is_refused(self):
        with patch.dict(os.environ, {"ODYSSEUS_ADMIN_TOKEN": "short"}, clear=True):
            with self.assertRaisesRegex(RuntimeError, "at least"):
                assert_safe_configuration()

    def test_loopback_without_token_is_allowed(self):
        with patch.dict(os.environ, {}, clear=True):
            assert_safe_configuration()
