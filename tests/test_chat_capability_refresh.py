import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.chat import router


class FakeJarvis:
    name = "Jarvis"

    def __init__(self):
        self.catalogue = None

    def set_capability_catalogue(self, catalogue):
        self.catalogue = catalogue

    async def run_with_history(self, user_message, history):
        return "Test response"


class TestChatCapabilityRefresh(unittest.TestCase):
    def setUp(self):
        self.jarvis = FakeJarvis()
        agent_manager = SimpleNamespace(
            get=lambda name: self.jarvis,
            agents={"jarvis": self.jarvis},
        )
        conversation_manager = SimpleNamespace(
            get_history=AsyncMock(return_value=[]),
            save_message=AsyncMock(),
        )
        app = FastAPI()
        app.include_router(router, prefix="/api")
        app.state.agent_manager = agent_manager
        app.state.conversation_manager = conversation_manager
        app.state.worker_manager = SimpleNamespace(worker_count=3, is_running=True)
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()

    def test_chat_refreshes_capabilities_before_calling_jarvis(self):
        response = self.client.post("/api/chat", json={"message": "What can you do?"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["response"], "Test response")
        self.assertIsNotNone(self.jarvis.catalogue)
        self.assertEqual(
            self.jarvis.catalogue["runtime"]["worker_pool"]["configured_workers"],
            3,
        )
        statuses = {
            item["id"]: item["status"]
            for item in self.jarvis.catalogue["capabilities"]
        }
        self.assertEqual(statuses["plugins"], "planned")
        self.assertEqual(statuses["web_research"], "unavailable")


if __name__ == "__main__":
    unittest.main()
