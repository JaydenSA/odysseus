import asyncio
import unittest

from app.core.orchestrator import Orchestrator


class FakeAgent:
    def __init__(self, name):
        self.name = name

    async def run(self, user_message, conversation_id):
        return f"{self.name} reviewed: {user_message}"


class FakeAgentManager:
    def __init__(self, agents=None):
        self.agents = agents or {
            name.lower(): FakeAgent(name)
            for name in ("Jarvis", "Researcher", "QA Engineer", "Project Manager", "Security Reviewer")
        }

    def get(self, name):
        return self.agents[name.lower()]


class FailingAgent(FakeAgent):
    async def run(self, user_message, conversation_id):
        raise RuntimeError("model request failed")


class RecordingJarvis(FakeAgent):
    def __init__(self):
        super().__init__("Jarvis")
        self.last_message = None

    async def run(self, user_message, conversation_id):
        self.last_message = user_message
        return "Synthesis based on completed findings."


class CancelledAgent(FakeAgent):
    async def run(self, user_message, conversation_id):
        raise asyncio.CancelledError()


class TestParallelReview(unittest.IsolatedAsyncioTestCase):
    async def test_specialists_run_and_jarvis_synthesizes(self):
        orchestrator = Orchestrator(
            agent_manager=FakeAgentManager(),
            task_manager=None,
            request_router=None,
        )
        result = await orchestrator.run_parallel_review("Review this design.")
        self.assertEqual(result["specialists"]["Researcher"]["status"], "completed")
        self.assertEqual(result["specialists"]["QA Engineer"]["status"], "completed")
        self.assertIn("Jarvis reviewed", result["synthesis"])



    async def test_empty_agent_list_is_rejected(self):
        orchestrator = Orchestrator(
            agent_manager=FakeAgentManager(),
            task_manager=None,
            request_router=None,
        )
        with self.assertRaisesRegex(ValueError, "at least one"):
            await orchestrator.run_parallel_review("Review", [])

    async def test_failed_specialist_is_not_presented_as_completed(self):
        jarvis = RecordingJarvis()
        manager = FakeAgentManager({
            "jarvis": jarvis,
            "researcher": FakeAgent("Researcher"),
            "qa engineer": FailingAgent("QA Engineer"),
        })
        orchestrator = Orchestrator(manager, None, None)

        result = await orchestrator.run_parallel_review(
            "Review this.",
            ["Researcher", "QA Engineer"],
        )

        self.assertEqual(result["specialists"]["Researcher"]["status"], "completed")
        self.assertEqual(result["specialists"]["QA Engineer"]["status"], "failed")
        self.assertIn("RuntimeError: model request failed", result["specialists"]["QA Engineer"]["error"])
        self.assertIn("COMPLETED SPECIALIST FINDINGS", jarvis.last_message)
        self.assertIn("SPECIALISTS THAT DID NOT COMPLETE", jarvis.last_message)
        self.assertIn("Researcher reviewed", jarvis.last_message)
        self.assertNotIn("QA Engineer reviewed", jarvis.last_message)

    async def test_all_failed_skips_jarvis_synthesis(self):
        jarvis = RecordingJarvis()
        manager = FakeAgentManager({
            "jarvis": jarvis,
            "researcher": FailingAgent("Researcher"),
        })
        orchestrator = Orchestrator(manager, None, None)

        result = await orchestrator.run_parallel_review(
            "Review this.",
            ["Researcher"],
        )

        self.assertEqual(result["specialists"]["Researcher"]["status"], "failed")
        self.assertIn("No specialist completed", result["synthesis"])
        self.assertIsNone(jarvis.last_message)

    async def test_cancelled_specialist_is_not_marked_completed(self):
        jarvis = RecordingJarvis()
        manager = FakeAgentManager({
            "jarvis": jarvis,
            "researcher": CancelledAgent("Researcher"),
        })
        orchestrator = Orchestrator(manager, None, None)

        result = await orchestrator.run_parallel_review(
            "Review this.",
            ["Researcher"],
        )

        self.assertEqual(result["specialists"]["Researcher"]["status"], "cancelled")
        self.assertIn("No specialist completed", result["synthesis"])
        self.assertIsNone(jarvis.last_message)

    async def test_jarvis_cannot_be_selected_as_specialist(self):
        orchestrator = Orchestrator(
            agent_manager=FakeAgentManager(),
            task_manager=None,
            request_router=None,
        )
        with self.assertRaises(ValueError):
            await orchestrator.run_parallel_review("Review", ["Jarvis"])


if __name__ == "__main__":
    unittest.main()
