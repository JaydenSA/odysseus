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
            "automations",
            "plugins",
            "model_settings",
            "context_settings",
            "execution_sandbox",
            "authentication",
            "secrets_vault",
            "automated_backups",
            "dynamic_delegation",
        ):
            self.assertEqual(by_id[capability]["status"], "planned")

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

    def test_runtime_snapshot_never_reports_execution_as_isolated(self):
        with patch.dict(os.environ, {"ODYSSEUS_ALLOW_CODE_EXECUTION": "true"}):
            runtime = build_runtime_snapshot()
        self.assertTrue(runtime["developer_execution"]["enabled"])
        self.assertFalse(runtime["developer_execution"]["isolated"])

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
