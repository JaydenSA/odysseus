"""needs_fix status, retry in the existing worktree, and gate-driven repair rounds."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.core.orchestrator import Orchestrator
from app.core.task_manager import TaskManager
from app.database.database import Database


class FakeAgent:
    name = "Developer"

    async def run(self, user_message, conversation_id=None):
        raise AssertionError("Developer tasks with a worktree must use the executor.")


class FakeAgentManager:
    def get(self, agent_name):
        return FakeAgent()


class FakeExecutor:
    def __init__(self, results):
        self.results = list(results)
        self.calls = 0

    async def execute(self, task, worktree):
        self.calls += 1
        return self.results.pop(0)


def result(failed=(), gate_passed=True):
    return {
        "summary": "attempt",
        "report": "ODYSSEUS VERIFICATION REPORT",
        "commit": "abc123",
        "sandbox": {"ran": True, "reason": None, "failed": list(failed)},
        "gate": {"passed": gate_passed, "problems": []},
    }


class NeedsFixTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.database = Database(Path(self.tmp.name) / "t.db")
        await self.database.initialize()
        self.tasks = TaskManager(self.database)

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def make_task(self, executor):
        task = await self.tasks.create_task(
            title="Build it", description="Build it", assigned_to="Developer"
        )
        await self.tasks.set_git_metadata(
            task.id, self.tmp.name, self.tmp.name, "odysseus/x", "base"
        )
        orchestrator = Orchestrator(FakeAgentManager(), self.tasks, None, executor)
        return task, orchestrator

    async def test_failing_checks_end_as_needs_fix_then_retry_resumes_worktree(self):
        executor = FakeExecutor([result(failed=["unittest"]), result()])
        task, orchestrator = await self.make_task(executor)

        first = await orchestrator.execute_task(task.id)
        self.assertEqual(first.status, "needs_fix")
        self.assertEqual(first.git_status, "review")

        retried = await self.tasks.retry_task(task.id)
        self.assertEqual(retried.status, "pending")

        second = await orchestrator.execute_task(task.id)
        self.assertEqual(executor.calls, 2)  # the retry ran in the worktree again
        self.assertEqual(second.status, "completed")

    async def test_unresolved_gate_problems_end_as_needs_fix(self):
        task, orchestrator = await self.make_task(FakeExecutor([result(gate_passed=False)]))
        self.assertEqual((await orchestrator.execute_task(task.id)).status, "needs_fix")

    async def test_completed_tasks_still_cannot_be_retried(self):
        task, orchestrator = await self.make_task(FakeExecutor([result()]))
        await orchestrator.execute_task(task.id)
        with self.assertRaises(ValueError):
            await self.tasks.retry_task(task.id)


class GateRepairRoundTests(unittest.IsolatedAsyncioTestCase):
    async def test_gate_failure_gets_repair_rounds_after_gate_rounds(self):
        from tests.test_developer_gate import BAD_PAGE, PACKAGE, ScriptedModel, call, make_task, new_repo
        from app.core.developer_executor import DeveloperExecutor

        model = ScriptedModel([
            call(action="write_files", files=[
                {"path": "package.json", "content": PACKAGE},
                {"path": "app/page.tsx", "content": BAD_PAGE},
            ]),
            call(action="finish", summary="done"),
            call(action="finish", summary="repair attempt"),
        ])
        env = {"ODYSSEUS_GATE_ROUNDS": "0", "ODYSSEUS_VERIFY_ROUNDS": "1"}
        with mock.patch.dict(os.environ, env), new_repo() as tmp:
            outcome = await DeveloperExecutor(model).execute(make_task(), tmp)
        self.assertIn("Sandbox repair round 1", outcome["summary"])
        repair = model.requests[-1]["messages"][1]["content"]
        self.assertIn("completeness_review", repair)
        self.assertFalse(outcome["gate"]["passed"])


class BotOutcomeMessageTests(unittest.TestCase):
    def test_outcome_shows_status_retry_hint_and_report(self):
        import bot

        text = bot.format_task_outcome({
            "id": "a6f57377-e77e", "status": "needs_fix",
            "result": "model chatter\n\nODYSSEUS VERIFICATION REPORT\nChecks failed: unittest",
        })
        self.assertIn("**needs_fix**", text)
        self.assertIn("!retry a6f57377-e77e", text)
        self.assertIn("Checks failed: unittest", text)
        self.assertNotIn("model chatter", text)


if __name__ == "__main__":
    unittest.main()
