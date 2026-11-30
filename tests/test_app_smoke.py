"""End-to-end smoke test of the real FastAPI app (lifespan, auth, new routers)."""
import os
import tempfile
import unittest
from functools import partial
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

TOKEN = "smoke-test-token-0123456789"


class AppSmokeTests(unittest.TestCase):
    def test_full_app_with_auth(self):
        with tempfile.TemporaryDirectory() as tmp:
            env = {"ODYSSEUS_ADMIN_TOKEN": TOKEN, "ODYSSEUS_WORKERS": "1",
                   "ODYSSEUS_LOG_DIR": tmp, "ODYSSEUS_MODEL_URL": "http://127.0.0.1:9"}
            with patch.dict(os.environ, env):
                import app.main as main
                from app.database.database import Database
                with patch.object(main, "Database", partial(Database, Path(tmp) / "smoke.db")):
                    with TestClient(main.app) as client:
                        auth = {"Authorization": f"Bearer {TOKEN}"}
                        self.assertEqual(client.get("/health").status_code, 200)
                        self.assertEqual(client.get("/api/agents").status_code, 401)
                        self.assertEqual(client.get("/api/agents", headers=auth).status_code, 200)

                        made = client.post("/api/automations", headers=auth, json={
                            "name": "ping", "trigger_type": "interval", "schedule": "3600",
                            "action_type": "record_note",
                            "action_params": {"project": "p", "content": "hello"}})
                        self.assertEqual(made.status_code, 200, made.text)
                        aid = made.json()["id"]
                        self.assertTrue(made.json()["next_run_at"])
                        run = client.post(f"/api/automations/{aid}/run", headers=auth).json()
                        self.assertIn(run["status"], {"running", "succeeded"})
                        bad = client.post("/api/automations", headers=auth, json={
                            "name": "x", "trigger_type": "manual", "action_type": "shell",
                            "action_params": {}})
                        self.assertEqual(bad.status_code, 400)

                        hook = client.post("/api/automations", headers=auth, json={
                            "name": "hook", "trigger_type": "webhook", "action_type": "record_note",
                            "action_params": {"project": "p", "content": "via hook"}}).json()
                        self.assertEqual(client.post(f"/hooks/{hook['id']}").status_code, 403)
                        ok = client.post(f"/hooks/{hook['id']}", headers={"X-Webhook-Token": hook["webhook_token"]})
                        self.assertEqual(ok.status_code, 200, ok.text)

                        settings = client.put("/api/settings/agents/jarvis", headers=auth,
                                              json={"temperature": 0.2})
                        self.assertEqual(settings.status_code, 200, settings.text)
                        self.assertEqual(settings.json()["temperature"], 0.2)
                        self.assertEqual(client.put("/api/settings/agents/jarvis", headers=auth,
                                                    json={"temperature": 9}).status_code, 400)
                        self.assertEqual(client.get("/api/settings/model", headers=auth).json()["reachable"], False)

                        plugin = client.post("/api/plugins", headers=auth, json={
                            "id": "demo", "name": "Demo", "version": "1.0.0", "permissions": ["read:files"]})
                        self.assertEqual(plugin.status_code, 200, plugin.text)
                        self.assertFalse(plugin.json()["connected"])

                        events = client.get("/api/audit", headers=auth).json()["items"]
                        self.assertTrue({"created", "agent_settings_updated", "plugin_installed"}
                                        <= {e["action"] for e in events})
                        self.assertEqual(client.get("/dashboard").status_code, 200)
