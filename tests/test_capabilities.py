import os
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from app.agents.jarvis import Jarvis
from app.core.capabilities import (
    CAPABILITIES,
    build_runtime_snapshot,
    get_capabilities,
)


class TestCapabilities(unittest.TestCase):
    def test_catalogue_has_unique_ids(self):
        catalogue = get_capabilities()
        ids = [item["id"] for item in catalogue["capabilities"]]
        self.assertEqual(len(ids), len(set(ids)))

    def test_every_capability_has_valid_status_and_explanation(self):
        valid_statuses = {
            "available",
            "available_with_limits",
            "partial",
            "planned",
            "unavailable",
        }
        for item in CAPABILITIES:
            with self.subTest(capability=item["id"]):
                self.assertIn(item["status"], valid_statuses)
                self.assertTrue(item["description"].strip())
                self.assertTrue(item["limits"].strip())

    def test_unimplemented_areas_are_not_claimed_available(self):
        by_id = {item["id"]: item for item in get_capabilities()["capabilities"]}
        for capability in (
            "plugins",
            "secrets_vault",
            "automated_backups",
            "dynamic_delegation",
        ):
            self.assertEqual(by_id[capability]["status"], "planned")

    def test_implemented_areas_are_available_only_with_limits(self):
        by_id = {item["id"]: item for item in get_capabilities()["capabilities"]}
        for capability in (
            "automations",
            "model_settings",
            "context_settings",
            "execution_sandbox",
            "authentication",
        ):
            self.assertEqual(by_id[capability]["status"], "available_with_limits")
            self.assertIn("limits", by_id[capability])

    def test_product_identity_and_safety_rules_are_present(self):
        catalogue = get_capabilities()
        self.assertEqual(catalogue["product"], "ODYSSEUS")
        self.assertTrue(catalogue["purpose"])
        self.assertTrue(catalogue["safety_rules"])
        self.assertTrue(catalogue["status_guide"])

    def test_runtime_snapshot_reports_actual_registered_agents_and_workers(self):
        agents = {
            "jarvis": SimpleNamespace(name="Jarvis"),
            "developer": SimpleNamespace(name="Developer"),
        }
        app_state = SimpleNamespace(
            agent_manager=SimpleNamespace(agents=agents),
            worker_manager=SimpleNamespace(worker_count=2, is_running=True),
        )
        runtime = build_runtime_snapshot(app_state)
        self.assertEqual(runtime["registered_agents"], ["Developer", "Jarvis"])
        self.assertEqual(runtime["worker_pool"]["configured_workers"], 2)
        self.assertTrue(runtime["worker_pool"]["running"])

    def test_execution_is_isolated_only_when_sandbox_enabled(self):
        env = {"ODYSSEUS_ALLOW_CODE_EXECUTION": "true", "ODYSSEUS_SANDBOX_ENABLED": "false"}
        with patch.dict(os.environ, env):
            runtime = build_runtime_snapshot()
        self.assertTrue(runtime["developer_execution"]["enabled"])
        self.assertFalse(runtime["developer_execution"]["isolated"])
        self.assertFalse(runtime["developer_execution"]["host_fallback"])

        env["ODYSSEUS_SANDBOX_ENABLED"] = "true"
        with patch.dict(os.environ, env):
            runtime = build_runtime_snapshot()
        self.assertTrue(runtime["developer_execution"]["isolated"])
        self.assertTrue(runtime["sandbox"]["enabled"])
        # Configuration only: Docker health is never inferred.
        self.assertFalse(runtime["sandbox"]["health_checked"])

    def test_execution_disabled_is_never_reported_isolated(self):
        env = {"ODYSSEUS_ALLOW_CODE_EXECUTION": "false", "ODYSSEUS_SANDBOX_ENABLED": "true"}
        with patch.dict(os.environ, env):
            runtime = build_runtime_snapshot()
        self.assertFalse(runtime["developer_execution"]["enabled"])
        self.assertFalse(runtime["developer_execution"]["isolated"])

    def test_authentication_flag_follows_admin_token(self):
        with patch.dict(os.environ, {"ODYSSEUS_ADMIN_TOKEN": ""}):
            self.assertFalse(build_runtime_snapshot()["dashboard_authentication_enabled"])
        with patch.dict(os.environ, {"ODYSSEUS_ADMIN_TOKEN": "x" * 24}):
            runtime = build_runtime_snapshot()
        self.assertTrue(runtime["dashboard_authentication_enabled"])
        self.assertNotIn("x" * 24, repr(runtime))

    def test_allowlist_count_merges_env_and_registered_repositories(self):
        registry = SimpleNamespace(paths=lambda: ["/r/a", "/r/b"])
        with patch.dict(os.environ, {"ODYSSEUS_ALLOWED_REPOSITORIES": os.pathsep.join(["/r/a", "/r/c"])}):
            runtime = build_runtime_snapshot(SimpleNamespace(repository_registry=registry))
        self.assertEqual(runtime["repository_allowlist_count"], 3)
        self.assertEqual(runtime["registered_project_repositories"], 2)

    def test_catalogue_text_does_not_contradict_implemented_features(self):
        by_id = {item["id"]: item for item in CAPABILITIES}
        self.assertNotIn("do not currently implement user authentication",
                         by_id["dashboard"]["limits"])
        self.assertEqual(by_id["web_research"]["status"], "partial")
        self.assertIn("/api/research/search", by_id["web_research"]["description"])
        self.assertNotIn("not automatically connected to Git", by_id["projects"]["limits"])

    def test_jarvis_receives_authoritative_capability_catalogue(self):
        jarvis = Jarvis(model_client=object())
        jarvis.set_capability_catalogue(get_capabilities())
        self.assertIn("CURRENT ODYSSEUS CAPABILITY CATALOGUE", jarvis.system_prompt)
        self.assertIn("execution_sandbox", jarvis.system_prompt)
        self.assertIn("Never pretend to have browsed", jarvis.system_prompt)

    def test_catalogue_returns_independent_copies(self):
        first = get_capabilities()
        first["capabilities"][0]["name"] = "Changed"
        second = get_capabilities()
        self.assertNotEqual(second["capabilities"][0]["name"], "Changed")


if __name__ == "__main__":
    unittest.main()
