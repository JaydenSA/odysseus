import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.control_center import router
from app.core.project_factory import ProjectFactory
from app.core.workspace_manager import WorkspaceManager


class TestProjectFactoryAPI(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        manager = WorkspaceManager(Path(self.temp_dir.name) / "projects")
        factory = ProjectFactory(manager)
        app = FastAPI()
        app.include_router(router, prefix="/api")
        app.state.workspace_manager = manager
        app.state.project_factory = factory
        app.state.agent_manager = SimpleNamespace(
            agents={"jarvis": SimpleNamespace(name="Jarvis")}
        )
        app.state.worker_manager = SimpleNamespace(
            worker_count=2,
            is_running=True,
        )
        self.client = TestClient(app)

    def tearDown(self):
        self.client.close()
        self.temp_dir.cleanup()

    def test_capability_catalogue_endpoint_includes_runtime_state(self):
        response = self.client.get("/api/capabilities")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["product"], "ODYSSEUS")
        self.assertEqual(body["runtime"]["registered_agents"], ["Jarvis"])
        self.assertEqual(body["runtime"]["worker_pool"]["configured_workers"], 2)
        self.assertIn("execution_sandbox", {item["id"] for item in body["capabilities"]})

    def test_template_catalogue_endpoint(self):
        response = self.client.get("/api/project-templates")
        self.assertEqual(response.status_code, 200)
        self.assertIn("fastapi", {item["id"] for item in response.json()["templates"]})

    def test_create_project_with_template(self):
        response = self.client.post("/api/projects", json={"name": "api-service", "template": "fastapi"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["project"]["template"], "fastapi")

    def test_legacy_create_request_defaults_to_empty_template(self):
        response = self.client.post("/api/projects", json={"name": "legacy-project"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["project"]["template"], "empty")

    def test_unknown_template_returns_bad_request(self):
        response = self.client.post("/api/projects", json={"name": "bad-project", "template": "unknown"})
        self.assertEqual(response.status_code, 400)

    def test_duplicate_project_returns_conflict(self):
        payload = {"name": "duplicate", "template": "python-cli"}
        self.assertEqual(self.client.post("/api/projects", json=payload).status_code, 200)
        self.assertEqual(self.client.post("/api/projects", json=payload).status_code, 409)

    def test_list_projects_includes_template_metadata(self):
        self.client.post("/api/projects", json={"name": "listed", "template": "node-cli"})
        response = self.client.get("/api/projects")
        self.assertEqual(response.status_code, 200)
        project = response.json()["projects"][0]
        self.assertEqual(project["template"], "node-cli")


if __name__ == "__main__":
    unittest.main()
