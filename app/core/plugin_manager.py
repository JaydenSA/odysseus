"""Plugin registry: versioned manifests, declared permissions and lifecycle.

This is the *platform foundation*: it validates manifests, records which
permissions the user granted, tracks enabled state and audits every change.
It does NOT run plugin code, perform OAuth, or hold credentials. A plugin is
reported as ``connected`` only when a health check has actually succeeded; until
a runtime exists, health stays ``unknown``.
"""

import json
import re
from datetime import datetime, timezone

SEMVER = re.compile(r"^\d+\.\d+\.\d+(?:[-+][0-9A-Za-z.-]+)?$")
ID_PATTERN = re.compile(r"^[a-z][a-z0-9-]{1,48}$")
READ_SCOPES = {"files", "web", "github", "email", "calendar"}
SECRET_KEYS = {"token", "secret", "password", "api_key", "apikey", "client_secret", "authorization"}
MANIFEST_KEYS = {"id", "name", "version", "description", "permissions", "homepage"}


class PluginError(ValueError):
    pass


def _walk_keys(value):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield str(key).lower()
            yield from _walk_keys(inner)
    elif isinstance(value, list):
        for inner in value:
            yield from _walk_keys(inner)


def valid_permission(permission: str) -> bool:
    if not isinstance(permission, str) or ":" not in permission:
        return False
    kind, scope = permission.split(":", 1)
    return kind in {"read", "write"} and scope in READ_SCOPES


def validate_manifest(manifest: dict) -> dict:
    if not isinstance(manifest, dict):
        raise PluginError("Manifest must be an object.")
    unknown = set(manifest) - MANIFEST_KEYS
    if unknown:
        raise PluginError(f"Unknown manifest field(s): {sorted(unknown)}.")
    if set(_walk_keys(manifest)) & SECRET_KEYS:
        raise PluginError("Manifests must not contain credentials or secret fields.")
    if not ID_PATTERN.match(str(manifest.get("id", ""))):
        raise PluginError("id must be lowercase letters, digits and hyphens (2-49 chars).")
    name = manifest.get("name")
    if not isinstance(name, str) or not 1 <= len(name) <= 100:
        raise PluginError("name must be 1-100 characters.")
    if not SEMVER.match(str(manifest.get("version", ""))):
        raise PluginError("version must be semantic (for example 1.0.0).")
    description = manifest.get("description", "")
    if not isinstance(description, str) or len(description) > 1000:
        raise PluginError("description must be text up to 1000 characters.")
    permissions = manifest.get("permissions", [])
    if not isinstance(permissions, list) or len(permissions) != len(set(permissions)):
        raise PluginError("permissions must be a list without duplicates.")
    bad = [p for p in permissions if not valid_permission(p)]
    if bad:
        raise PluginError(
            f"Unsupported permission(s): {bad}. Use read:<scope> or write:<scope> "
            f"with scope in {sorted(READ_SCOPES)}."
        )
    return {
        "id": manifest["id"], "name": name, "version": manifest["version"],
        "description": description, "permissions": sorted(permissions),
        "homepage": manifest.get("homepage") if isinstance(manifest.get("homepage"), str) else None,
    }


class PluginManager:
    def __init__(self, database, audit=None):
        self.database = database
        self.audit = audit

    async def initialize(self) -> None:
        await self.database.execute(
            """CREATE TABLE IF NOT EXISTS plugins (
                   id TEXT PRIMARY KEY, manifest TEXT NOT NULL, granted TEXT NOT NULL DEFAULT '[]',
                   enabled INTEGER NOT NULL DEFAULT 0, health TEXT NOT NULL DEFAULT 'unknown',
                   health_checked_at TEXT, installed_at TEXT NOT NULL, updated_at TEXT NOT NULL)"""
        )

    @staticmethod
    def _row(row: dict) -> dict:
        manifest = json.loads(row["manifest"])
        granted = json.loads(row["granted"])
        requested = manifest["permissions"]
        return {
            **manifest,
            "granted_permissions": granted,
            "pending_permissions": sorted(set(requested) - set(granted)),
            "enabled": bool(row["enabled"]),
            "health": row["health"],
            "connected": row["health"] == "healthy",
            "installed_at": row["installed_at"],
        }

    async def get(self, plugin_id: str) -> dict:
        row = await self.database.fetch_one("SELECT * FROM plugins WHERE id = ?", (plugin_id,))
        if not row:
            raise KeyError(plugin_id)
        return self._row(row)

    async def list_plugins(self) -> "list[dict]":
        rows = await self.database.fetch_all("SELECT * FROM plugins ORDER BY id")
        return [self._row(r) for r in rows]

    async def install(self, manifest: dict, actor: str = "api") -> dict:
        clean = validate_manifest(manifest)
        existing = await self.database.fetch_one("SELECT manifest FROM plugins WHERE id = ?", (clean["id"],))
        now = datetime.now(timezone.utc).isoformat()
        if existing:
            old = json.loads(existing["manifest"])
            if tuple(map(int, old["version"].split("-")[0].split("+")[0].split("."))) >= \
               tuple(map(int, clean["version"].split("-")[0].split("+")[0].split("."))):
                raise PluginError(f"{clean['id']} {old['version']} is installed; supply a newer version to upgrade.")
            # An upgrade never keeps permissions it did not previously earn, and is disabled
            # until the user re-enables it, because requested permissions may have changed.
            granted = [p for p in json.loads((await self.database.fetch_one(
                "SELECT granted FROM plugins WHERE id = ?", (clean["id"],)))["granted"])
                if p in clean["permissions"]]
            await self.database.execute(
                "UPDATE plugins SET manifest=?, granted=?, enabled=0, health='unknown', updated_at=? WHERE id=?",
                (json.dumps(clean), json.dumps(granted), now, clean["id"]))
            action = "plugin_upgraded"
        else:
            await self.database.execute(
                "INSERT INTO plugins (id, manifest, installed_at, updated_at) VALUES (?,?,?,?)",
                (clean["id"], json.dumps(clean), now, now))
            action = "plugin_installed"
        await self._audit(action, {"id": clean["id"], "version": clean["version"],
                                   "permissions": clean["permissions"]}, actor)
        return await self.get(clean["id"])

    async def grant(self, plugin_id: str, permissions: "list[str]", actor: str = "api") -> dict:
        plugin = await self.get(plugin_id)
        bad = [p for p in permissions if p not in plugin["permissions"]]
        if bad:
            raise PluginError(f"Cannot grant permissions the manifest does not declare: {bad}.")
        granted = sorted(set(plugin["granted_permissions"]) | set(permissions))
        await self.database.execute("UPDATE plugins SET granted=?, updated_at=? WHERE id=?",
                                    (json.dumps(granted), datetime.now(timezone.utc).isoformat(), plugin_id))
        await self._audit("permissions_granted", {"id": plugin_id, "permissions": sorted(permissions)}, actor)
        return await self.get(plugin_id)

    async def revoke(self, plugin_id: str, permissions: "list[str]", actor: str = "api") -> dict:
        plugin = await self.get(plugin_id)
        granted = sorted(set(plugin["granted_permissions"]) - set(permissions))
        await self.database.execute("UPDATE plugins SET granted=?, updated_at=? WHERE id=?",
                                    (json.dumps(granted), datetime.now(timezone.utc).isoformat(), plugin_id))
        await self._audit("permissions_revoked", {"id": plugin_id, "permissions": sorted(permissions)}, actor)
        return await self.get(plugin_id)

    async def set_enabled(self, plugin_id: str, enabled: bool, actor: str = "api") -> dict:
        plugin = await self.get(plugin_id)
        if enabled and plugin["pending_permissions"]:
            raise PluginError(
                "Grant every declared permission (or reinstall a manifest requesting fewer) "
                f"before enabling. Pending: {plugin['pending_permissions']}."
            )
        await self.database.execute("UPDATE plugins SET enabled=?, updated_at=? WHERE id=?",
                                    (int(enabled), datetime.now(timezone.utc).isoformat(), plugin_id))
        await self._audit("plugin_enabled" if enabled else "plugin_disabled", {"id": plugin_id}, actor)
        return await self.get(plugin_id)

    async def uninstall(self, plugin_id: str, actor: str = "api") -> None:
        await self.get(plugin_id)
        await self.database.execute("DELETE FROM plugins WHERE id=?", (plugin_id,))
        await self._audit("plugin_uninstalled", {"id": plugin_id}, actor)

    async def record_health(self, plugin_id: str, healthy: bool, actor: str = "health-check") -> dict:
        """Called by a future plugin runtime after a *real* credential/health check."""
        await self.get(plugin_id)
        await self.database.execute(
            "UPDATE plugins SET health=?, health_checked_at=? WHERE id=?",
            ("healthy" if healthy else "unhealthy", datetime.now(timezone.utc).isoformat(), plugin_id))
        await self._audit("plugin_health", {"id": plugin_id, "healthy": healthy}, actor)
        return await self.get(plugin_id)

    async def _audit(self, action: str, details: dict, actor: str) -> None:
        if self.audit:
            await self.audit.record("plugin", action, details, actor)
