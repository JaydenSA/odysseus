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



if __name__ == "__main__":
    unittest.main()
