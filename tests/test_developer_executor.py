import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from app.core.developer_executor import DeveloperExecutor
from app.core.git_manager import GitManager


class FakeModel:
    def __init__(self):
        self.responses = [
            json.dumps({"action": "write_file", "path": "new.txt", "content": "created by agent\n"}),
            json.dumps({"action": "finish", "summary": "Created new.txt"}),
        ]

    async def chat(self, **kwargs):
        return self.responses.pop(0)


class TestDeveloperExecutor(unittest.IsolatedAsyncioTestCase):
    async def test_agent_writes_and_commits_only_in_task_worktree(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
            (repo / "README.md").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "initial"], check=True, capture_output=True)

            worktree = root / "worktrees" / "agent-task"
            GitManager().create_task_worktree(repo, worktree, "agent-task")
            task = SimpleNamespace(
                id="agent-task", title="Create a file",
                description="Create new.txt", git_repository_path=str(repo),
            )
            result = await DeveloperExecutor(FakeModel()).execute(task, worktree)
            self.assertEqual(result["summary"], "Created new.txt")
            self.assertIsNotNone(result["commit"])
            self.assertEqual((worktree / "new.txt").read_text(encoding="utf-8"), "created by agent\n")
            self.assertFalse((repo / "new.txt").exists())
            branch = subprocess.run(
                ["git", "-C", str(worktree), "branch", "--show-current"],
                check=True, capture_output=True, text=True,
            ).stdout.strip()
            self.assertEqual(branch, "odysseus/agent-task")


    async def test_qwen_think_tags_and_json_fences_are_accepted(self):
        raw = '<think>Need inspect files first.</think>\n```json\n{"action":"finish","summary":"Done"}\n```'
        parsed = DeveloperExecutor._parse_tool_call(raw)
        self.assertEqual(parsed["action"], "finish")
        self.assertEqual(parsed["summary"], "Done")

    async def test_invalid_python_is_not_committed_and_agent_gets_error(self):
        class RepairingModel:
            def __init__(self):
                self.responses = [
                    json.dumps({"action": "write_file", "path": "broken.py", "content": "def broken(:\n    pass\n"}),
                    json.dumps({"action": "finish", "summary": "Created Python file"}),
                    json.dumps({"action": "write_file", "path": "broken.py", "content": "def fixed():\n    return True\n"}),
                    json.dumps({"action": "finish", "summary": "Created valid Python file"}),
                ]
                self.prompts = []

            async def chat(self, **kwargs):
                self.prompts.append(kwargs["messages"][-1]["content"])
                return self.responses.pop(0)

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()
            subprocess.run(["git", "init", "-b", "main", str(repo)], check=True, capture_output=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.name", "Test"], check=True)
            subprocess.run(["git", "-C", str(repo), "config", "user.email", "test@example.invalid"], check=True)
            (repo / "README.md").write_text("base\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(repo), "add", "-A"], check=True)
            subprocess.run(["git", "-C", str(repo), "commit", "-m", "initial"], check=True, capture_output=True)
            worktree = root / "worktrees" / "repair-task"
            GitManager().create_task_worktree(repo, worktree, "repair-task")
            task = SimpleNamespace(
                id="repair-task", title="Create Python file",
                description="Create valid Python", git_repository_path=str(repo),
            )
            model = RepairingModel()
            result = await DeveloperExecutor(model).execute(task, worktree)
            self.assertTrue(result["verification"]["passed"])
            self.assertEqual(result["verification"]["checked"], 1)
            self.assertIn("AUTOMATIC SYNTAX CHECK FAILED", model.prompts[2])
            self.assertIn("def fixed", (worktree / "broken.py").read_text(encoding="utf-8"))



    async def test_detected_project_profile_is_sent_to_model(self):
        class InspectingModel:
            def __init__(self):
                self.initial_messages = None

            async def chat(self, **kwargs):
                self.initial_messages = kwargs["messages"]
                return json.dumps({
                    "action": "finish",
                    "summary": "Inspected project profile",
                })

        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            repo = root / "repo"
            repo.mkdir()

            subprocess.run(
                ["git", "init", "-b", "main", str(repo)],
                check=True, capture_output=True,
            )
            subprocess.run(
                ["git", "-C", str(repo), "config", "user.name", "Test"],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(repo), "config", "user.email",
                 "test@example.invalid"],
                check=True,
            )

            (repo / "package.json").write_text(
                json.dumps({
                    "dependencies": {
                        "next": "15.0.0",
                        "react": "19.0.0",
                    },
                    "devDependencies": {
                        "typescript": "5.7.0",
                    },
                }),
                encoding="utf-8",
            )
            (repo / "app").mkdir()
            (repo / "app" / "page.tsx").write_text(
                "export default function Page() { return <main>Hello</main>; }",
                encoding="utf-8",
            )

            subprocess.run(
                ["git", "-C", str(repo), "add", "-A"],
                check=True,
            )
            subprocess.run(
                ["git", "-C", str(repo), "commit", "-m", "initial"],
                check=True, capture_output=True,
            )

            worktree = root / "worktrees" / "profile-task"
            GitManager().create_task_worktree(
                repo, worktree, "profile-task",
            )

            task = SimpleNamespace(
                id="profile-task",
                title="Inspect Next.js project",
                description="Inspect the existing project.",
                git_repository_path=str(repo),
            )
            model = InspectingModel()

            await DeveloperExecutor(model).execute(task, worktree)

            self.assertIsNotNone(model.initial_messages)
            initial_user_message = model.initial_messages[1]["content"]
            self.assertIn("DETECTED PROJECT PROFILE", initial_user_message)
            self.assertIn('"primary_type": "nextjs"', initial_user_message)
            self.assertIn('"TypeScript"', initial_user_message)
            self.assertIn('"Next.js"', initial_user_message)


    def test_system_prompt_requires_complete_framework_aware_projects(self):
        prompt = DeveloperExecutor.SYSTEM_PROMPT

        required_guidance = [
            "plan",
            "architecture",
            "complete application",
            "existing conventions",
            "required files",
            "dependency installation",
            "available checks",
            "missing dependencies",
        ]

        for phrase in required_guidance:
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, prompt.lower())


class TestDeveloperStepConfiguration(unittest.TestCase):
    def test_default_step_limit_is_40(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {}, clear=True):
            self.assertEqual(DeveloperExecutor.configured_max_steps(), 40)

    def test_custom_step_limit_is_respected(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {"ODYSSEUS_MAX_TOOL_STEPS": "60"}, clear=True):
            self.assertEqual(DeveloperExecutor.configured_max_steps(), 60)

    def test_step_limit_cannot_exceed_100(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {"ODYSSEUS_MAX_TOOL_STEPS": "500"}, clear=True):
            self.assertEqual(DeveloperExecutor.configured_max_steps(), 100)

    def test_step_limit_cannot_be_less_than_one(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {"ODYSSEUS_MAX_TOOL_STEPS": "0"}, clear=True):
            self.assertEqual(DeveloperExecutor.configured_max_steps(), 1)

    def test_invalid_step_limit_uses_default(self):
        from unittest.mock import patch

        with patch.dict("os.environ", {"ODYSSEUS_MAX_TOOL_STEPS": "invalid"}, clear=True):
            self.assertEqual(DeveloperExecutor.configured_max_steps(), 40)


if __name__ == "__main__":
    unittest.main()


class DeveloperResilienceTests(unittest.IsolatedAsyncioTestCase):
    def test_compaction_keeps_task_and_drops_old_exchanges(self):
        from app.core.developer_executor import DeveloperExecutor

        messages = [
            {"role": "system", "content": "s"},
            {"role": "user", "content": "task"},
        ]
        for i in range(10):
            messages.append({"role": "assistant", "content": "a" * 2000})
            messages.append({"role": "user", "content": "r" * 2000})

        self.assertTrue(DeveloperExecutor._compact_messages(messages, 12000))
        self.assertLessEqual(sum(len(m["content"]) for m in messages), 12500)
        self.assertEqual(messages[0]["role"], "system")
        self.assertIn("task", messages[1]["content"])
        self.assertEqual(messages[2]["role"], "assistant")

    def test_large_tool_results_are_truncated(self):
        from app.core.developer_executor import DeveloperExecutor

        text = DeveloperExecutor._result_text({"content": "x" * 50000})
        self.assertLess(len(text), 7000)
        self.assertIn("truncated", text)

    async def test_invalid_json_is_fed_back_instead_of_failing(self):
        import tempfile
        from types import SimpleNamespace
        from app.core.developer_executor import DeveloperExecutor

        replies = iter([
            "not json at all",
            '{"action": "finish", "summary": "done"}',
        ])

        class Model:
            async def chat(self, **kwargs):
                return next(replies)

        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            task = SimpleNamespace(
                id="t", title="T", description="D", git_repository_path=None
            )
            result = await DeveloperExecutor(Model()).execute(task, tmp)
        self.assertEqual(result["summary"], "done")

    async def test_context_overflow_compacts_and_retries(self):
        import tempfile
        from types import SimpleNamespace
        from app.core.developer_executor import DeveloperExecutor

        class Overflow(Exception):
            is_context_overflow = True

        calls = {"n": 0}

        class Model:
            async def chat(self, **kwargs):
                calls["n"] += 1
                if calls["n"] == 1:
                    raise Overflow("exceeds the available context size")
                return '{"action": "finish", "summary": "ok"}'

        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["git", "init", "-q", tmp], check=True)
            task = SimpleNamespace(
                id="t", title="T", description="D", git_repository_path=None
            )
            result = await DeveloperExecutor(Model()).execute(task, tmp)
        self.assertEqual(result["summary"], "ok")
        self.assertEqual(calls["n"], 2)
