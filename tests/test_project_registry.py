import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient

from app.api.control_center import router
from app.api.workflow import _allowed_repository
from app.core import project_registry
from app.core.project_factory import ProjectFactory
from app.core.project_registry import (
    RegistrationError,
    RepositoryRegistry,
    git_state,
    prepare_repository,
)
from app.core.workspace_manager import WorkspaceManager
from app.database.database import Database


def git(path, *args):
    return subprocess.run(["git", "-C", str(path), *args], capture_output=True, text=True)


class PrepareRepositoryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_plain_folder_becomes_own_repo_with_initial_commit(self):
        project = self.root / "app"
        project.mkdir()
        (project / "main.py").write_text("print('hi')\n")
        result = prepare_repository(project)
        self.assertTrue(result["initialized"])
        self.assertTrue(result["committed"])
        self.assertTrue(result["gitignore_created"])
        self.assertEqual(result["branch"], "main")
        tracked = git(project, "ls-files").stdout.split()
        self.assertIn("main.py", tracked)
        self.assertIn(".gitignore", tracked)
        self.assertEqual(git(project, "status", "--porcelain").stdout, "")

    def test_repo_without_commits_gets_initial_commit(self):
        project = self.root / "empty"
        project.mkdir()
        git(project, "init", "-b", "main")
        result = prepare_repository(project)
        self.assertFalse(result["initialized"])
        self.assertTrue(result["committed"])
        self.assertTrue(git_state(project)["has_commits"])

    def test_existing_history_is_left_untouched(self):
        project = self.root / "existing"
        project.mkdir()
        prepare_repository(project)
        head = git(project, "rev-parse", "HEAD").stdout
        (project / "work.txt").write_text("uncommitted")
        result = prepare_repository(project)
        self.assertFalse(result["committed"])
        self.assertEqual(git(project, "rev-parse", "HEAD").stdout, head)
        self.assertIn("work.txt", git(project, "status", "--porcelain").stdout)

    def test_existing_gitignore_is_respected_and_node_modules_not_committed(self):
        project = self.root / "web"
        (project / "node_modules" / "pkg").mkdir(parents=True)
        (project / "node_modules" / "pkg" / "index.js").write_text("x")
        (project / ".gitignore").write_text("node_modules/\n")
        (project / "package.json").write_text("{}")
        result = prepare_repository(project)
        self.assertFalse(result["gitignore_created"])
        tracked = git(project, "ls-files").stdout.split()
        self.assertNotIn("node_modules/pkg/index.js", tracked)
        self.assertIn("package.json", tracked)

    def test_secret_files_block_the_initial_commit(self):
        project = self.root / "leaky"
        project.mkdir()
        (project / ".gitignore").write_text("")  # does not ignore .env
        (project / ".env").write_text("TOKEN=abc")
        with self.assertRaises(RegistrationError) as ctx:
            prepare_repository(project)
        self.assertIn(".env", str(ctx.exception))
        self.assertNotIn("abc", str(ctx.exception))
        self.assertFalse(git_state(project)["has_commits"])
        self.assertEqual(git(project, "diff", "--cached", "--name-only").stdout, "")

    def test_env_example_is_not_treated_as_secret(self):
        project = self.root / "ok"
        project.mkdir()
        (project / ".gitignore").write_text("")
        (project / ".env.example").write_text("TOKEN=")
        self.assertTrue(prepare_repository(project)["committed"])

    def test_folder_inside_another_repo_with_git_file_is_refused(self):
        project = self.root / "sub"
        project.mkdir()
        (project / ".git").write_text("gitdir: elsewhere\n")
        with self.assertRaises(RegistrationError):
            prepare_repository(project)

    def test_odysseus_source_tree_is_refused(self):
        with self.assertRaises(RegistrationError):
            prepare_repository(project_registry.ODYSSEUS_ROOT)
        with self.assertRaises(RegistrationError):
            prepare_repository(project_registry.ODYSSEUS_ROOT.parent)

    def test_hooks_are_not_run(self):
        project = self.root / "hooked"
        project.mkdir()
        git(project, "init", "-b", "main")
        marker = self.root / "hook-ran"
        hook = project / ".git" / "hooks" / "pre-commit"
        hook.write_text(f"#!/bin/sh\ntouch {marker}\nexit 1\n")
        hook.chmod(0o755)
        self.assertTrue(prepare_repository(project)["committed"])
        self.assertFalse(marker.exists())

    def test_git_state_reports_nested_folder(self):
        outer = self.root / "outer"
        outer.mkdir()
        prepare_repository(outer)
        inner = outer / "inner"
        inner.mkdir()
        self.assertTrue(git_state(inner)["inside_other_repository"])
        self.assertFalse(git_state(inner)["own_repository"])


class RegistryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db = Database(Path(self.tmp.name) / "t.db")
        await self.db.initialize()

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_register_persists_and_survives_restart(self):
        project = Path(self.tmp.name) / "proj"
        project.mkdir()
        registry = RepositoryRegistry(self.db)
        await registry.initialize()
        await registry.register(project, "proj")
        self.assertTrue(registry.is_registered(project))

        reloaded = RepositoryRegistry(self.db)
        self.assertEqual(await reloaded.initialize(), 1)
        self.assertEqual(reloaded.paths(), [str(project.resolve())])

        self.assertTrue(await reloaded.unregister(project))
        self.assertFalse(await reloaded.unregister(project))
        self.assertTrue((project / ".git").is_dir())  # files untouched

    async def test_failed_preparation_does_not_register(self):
        project = Path(self.tmp.name) / "bad"
        project.mkdir()
        (project / ".gitignore").write_text("")
        (project / "id_rsa").write_text("key")
        registry = RepositoryRegistry(self.db)
        await registry.initialize()
        with self.assertRaises(RegistrationError):
            await registry.register(project, "bad")
        self.assertEqual(registry.paths(), [])


class AllowlistTests(unittest.TestCase):
    def test_registered_paths_extend_env_allowlist(self):
        with tempfile.TemporaryDirectory() as tmp:
            repo = Path(tmp)
            with patch.dict(os.environ, {"ODYSSEUS_ALLOWED_REPOSITORIES": ""}):
                with self.assertRaises(PermissionError):
                    _allowed_repository(str(repo))
                self.assertEqual(_allowed_repository(str(repo), [str(repo)]), repo.resolve())


class ProjectRegistrationAPITests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        manager = WorkspaceManager(Path(self.tmp.name) / "projects")
        app = FastAPI()
        app.include_router(router, prefix="/api")
        app.state.workspace_manager = manager
        app.state.project_factory = ProjectFactory(manager)
        self.db = Database(Path(self.tmp.name) / "api.db")
        import asyncio
        asyncio.run(self.db.initialize())
        self.registry = RepositoryRegistry(self.db)
        asyncio.run(self.registry.initialize())
        app.state.repository_registry = self.registry
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.tmp.cleanup()

    def test_create_without_registration_leaves_git_alone(self):
        body = self.client.post("/api/projects", json={"name": "plain"}).json()
        self.assertNotIn("registration", body)
        project = self.client.get("/api/projects").json()["projects"][0]
        self.assertFalse(project["registered_for_developer"])
        self.assertFalse(project["developer_ready"])

    def test_create_and_register_makes_project_developer_ready(self):
        response = self.client.post("/api/projects", json={
            "name": "svc", "template": "fastapi", "register_for_developer": True})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["registration"]["committed"])
        project = self.client.get("/api/projects").json()["projects"][0]
        self.assertTrue(project["developer_ready"])
        self.assertTrue(project["git"]["own_repository"])
        self.assertEqual(project["git"]["branch"], "main")

    def test_register_existing_then_unregister(self):
        self.client.post("/api/projects", json={"name": "later"})
        response = self.client.post("/api/projects/later/register")
        self.assertEqual(response.status_code, 200, response.text)
        self.assertTrue(response.json()["project"]["developer_ready"])
        self.assertEqual(self.client.delete("/api/projects/later/register").status_code, 200)
        self.assertEqual(self.client.delete("/api/projects/later/register").status_code, 404)
        self.assertFalse(self.client.get("/api/projects").json()["projects"][0]["registered_for_developer"])

    def test_register_unknown_or_unsafe_names(self):
        self.assertEqual(self.client.post("/api/projects/missing/register").status_code, 404)
        self.assertIn(self.client.post("/api/projects/..%2F..%2Fetc/register").status_code, {400, 404})

    def test_registration_failure_is_reported_not_hidden(self):
        self.client.post("/api/projects", json={"name": "leaky"})
        root = Path(self.tmp.name) / "projects" / "leaky"
        (root / "credentials.json").write_text("{}")
        (root / ".gitignore").write_text("")
        response = self.client.post("/api/projects/leaky/register")
        self.assertEqual(response.status_code, 400)
        self.assertIn("credentials.json", response.json()["detail"])
        self.assertFalse(self.registry.paths())


if __name__ == "__main__":
    unittest.main()
