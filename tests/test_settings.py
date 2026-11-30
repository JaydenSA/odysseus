import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.agents.jarvis import Jarvis
from app.core.audit import AuditLog
from app.core.settings_manager import SettingsError, SettingsManager
from app.database.database import Database
from app.models.llama_client import LlamaClient


class SettingsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "s.db")
        await self.db.initialize()
        self.client = LlamaClient("http://127.0.0.1:8080")
        self.jarvis = Jarvis(self.client)
        self.agents = SimpleNamespace(agents={"jarvis": self.jarvis})
        self.audit = AuditLog(self.db)
        await self.audit.initialize()
        self.mgr = SettingsManager(self.db, self.agents, self.client, self.audit)
        await self.mgr.initialize()

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_update_applies_to_live_agent_and_persists(self):
        result = await self.mgr.update("Jarvis", {"temperature": 0.1, "max_tokens": 1200})
        self.assertEqual(self.jarvis.temperature, 0.1)
        self.assertEqual(self.jarvis.max_tokens, 1200)
        self.assertEqual(result["overridden"], ["max_tokens", "temperature"])
        # a fresh manager (restart) re-applies stored settings
        self.jarvis.temperature = 0.9
        again = SettingsManager(self.db, self.agents, self.client)
        self.assertEqual(await again.initialize(), 1)
        self.assertEqual(self.jarvis.temperature, 0.1)

    async def test_custom_endpoint_gets_its_own_client(self):
        await self.mgr.update("jarvis", {"endpoint": "http://127.0.0.1:9090/", "timeout_seconds": 90})
        self.assertIsNot(self.jarvis.model_client, self.client)
        self.assertEqual(self.jarvis.model_client.base_url, "http://127.0.0.1:9090")
        self.assertEqual(self.jarvis.model_client.timeout.total, 90)
        await self.mgr.update("jarvis", {"endpoint": None})
        self.assertEqual(self.jarvis.model_client.base_url, "http://127.0.0.1:8080")

    async def test_reset_restores_defaults(self):
        default_temp = self.jarvis.temperature
        await self.mgr.update("jarvis", {"temperature": 0.0, "endpoint": "http://127.0.0.1:9000"})
        result = await self.mgr.reset("jarvis")
        self.assertEqual(self.jarvis.temperature, default_temp)
        self.assertIs(self.jarvis.model_client, self.client)
        self.assertEqual(result["overridden"], [])

    async def test_validation(self):
        bad = [
            {"temperature": 5}, {"temperature": True}, {"max_tokens": 5},
            {"max_tokens": 10**6}, {"timeout_seconds": 1}, {"provider": "openai"},
            {"endpoint": "ftp://127.0.0.1"}, {"endpoint": "http://evil.example.com"},
            {"endpoint": "http://user:pw@127.0.0.1"}, {"unknown": 1}, {},
        ]
        for changes in bad:
            with self.assertRaises(SettingsError, msg=str(changes)):
                await self.mgr.update("jarvis", changes)

    async def test_private_hosts_allowed_and_allowlist(self):
        await self.mgr.update("jarvis", {"endpoint": "http://192.168.1.20:8080"})
        import os
        from unittest.mock import patch
        with patch.dict(os.environ, {"ODYSSEUS_ALLOWED_MODEL_HOSTS": "gpu.lan"}):
            await self.mgr.update("jarvis", {"endpoint": "http://gpu.lan:8080"})

    async def test_unknown_agent_and_audit(self):
        with self.assertRaises(KeyError):
            await self.mgr.update("ghost", {"temperature": 0.1})
        await self.mgr.update("jarvis", {"temperature": 0.3})
        events = await self.audit.recent(category="settings")
        self.assertEqual(events[0]["action"], "agent_settings_updated")
        self.assertEqual(events[0]["details"]["changed"], ["temperature"])


class ModelInfoTests(unittest.IsolatedAsyncioTestCase):
    async def test_reports_server_context_without_inventing(self):
        class Resp:
            def __init__(self, status, data):
                self.status, self._data = status, data
            async def __aenter__(self): return self
            async def __aexit__(self, *a): return False
            async def json(self): return self._data

        class Session:
            def __init__(self, props):
                self.props = props
            def get(self, url, timeout=None):
                if url.endswith("/props"):
                    return Resp(*self.props)
                return Resp(200, {"data": [{"id": "qwen3"}]})

        mgr = SettingsManager(None, SimpleNamespace(agents={}), LlamaClient("http://127.0.0.1:8080"))
        ok = await mgr.model_info(Session((200, {"default_generation_settings": {"n_ctx": 16384}, "model_alias": "qwen"})))
        self.assertEqual(ok["context_window"], 16384)
        self.assertIn("restart", ok["note"])
        missing = await mgr.model_info(Session((404, {})))
        self.assertIsNone(missing["context_window"])
        self.assertEqual(missing["model"], "qwen3")
