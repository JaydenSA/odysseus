import tempfile
import unittest
from pathlib import Path

from app.core.audit import AuditLog
from app.core.plugin_manager import PluginError, PluginManager, validate_manifest
from app.database.database import Database

MANIFEST = {"id": "github-reader", "name": "GitHub reader", "version": "1.0.0",
            "description": "Read issues", "permissions": ["read:github"]}


class ManifestTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(validate_manifest(MANIFEST)["permissions"], ["read:github"])

    def test_rejections(self):
        bad = [
            {**MANIFEST, "id": "Bad_ID"}, {**MANIFEST, "version": "1.0"},
            {**MANIFEST, "permissions": ["admin:all"]}, {**MANIFEST, "permissions": ["read:github", "read:github"]},
            {**MANIFEST, "extra": 1}, {**MANIFEST, "description": {"api_key": "x"}},
            {**MANIFEST, "name": ""}, "not a dict",
        ]
        for manifest in bad:
            with self.assertRaises(PluginError, msg=str(manifest)):
                validate_manifest(manifest)

    def test_secrets_forbidden_anywhere(self):
        with self.assertRaises(PluginError):
            validate_manifest({**MANIFEST, "homepage": "x", "permissions": [], "name": "n",
                               "description": "d", "id": "ab", "version": "1.0.0", "token": "t"})


class LifecycleTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        db = Database(Path(self.tmp.name) / "p.db")
        await db.initialize()
        self.audit = AuditLog(db)
        await self.audit.initialize()
        self.mgr = PluginManager(db, self.audit)
        await self.mgr.initialize()

    async def asyncTearDown(self):
        self.tmp.cleanup()

    async def test_install_is_disabled_and_not_connected(self):
        plugin = await self.mgr.install(MANIFEST)
        self.assertFalse(plugin["enabled"])
        self.assertFalse(plugin["connected"])
        self.assertEqual(plugin["pending_permissions"], ["read:github"])

    async def test_cannot_enable_until_permissions_granted(self):
        await self.mgr.install(MANIFEST)
        with self.assertRaisesRegex(PluginError, "Pending"):
            await self.mgr.set_enabled("github-reader", True)
        await self.mgr.grant("github-reader", ["read:github"])
        self.assertTrue((await self.mgr.set_enabled("github-reader", True))["enabled"])

    async def test_cannot_grant_undeclared_permission(self):
        await self.mgr.install(MANIFEST)
        with self.assertRaises(PluginError):
            await self.mgr.grant("github-reader", ["write:github"])

    async def test_connected_only_after_real_health_check(self):
        await self.mgr.install(MANIFEST)
        self.assertFalse((await self.mgr.get("github-reader"))["connected"])
        self.assertTrue((await self.mgr.record_health("github-reader", True))["connected"])
        self.assertFalse((await self.mgr.record_health("github-reader", False))["connected"])

    async def test_upgrade_resets_enabled_and_drops_stale_grants(self):
        await self.mgr.install({**MANIFEST, "permissions": ["read:github", "write:github"]})
        await self.mgr.grant("github-reader", ["read:github", "write:github"])
        await self.mgr.set_enabled("github-reader", True)
        with self.assertRaises(PluginError):
            await self.mgr.install({**MANIFEST, "permissions": ["read:github"]})  # same version
        upgraded = await self.mgr.install({**MANIFEST, "version": "1.1.0", "permissions": ["read:github"]})
        self.assertFalse(upgraded["enabled"])
        self.assertEqual(upgraded["granted_permissions"], ["read:github"])

    async def test_uninstall_and_audit(self):
        await self.mgr.install(MANIFEST)
        await self.mgr.uninstall("github-reader")
        with self.assertRaises(KeyError):
            await self.mgr.get("github-reader")
        actions = [e["action"] for e in await self.audit.recent(category="plugin")]
        self.assertEqual(actions[:2], ["plugin_uninstalled", "plugin_installed"])
