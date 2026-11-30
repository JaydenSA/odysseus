"""Validated, persisted per-agent model settings with real server-reported context.

Settings are stored in SQLite, validated, audited and applied to the live agent
objects (no restart needed for temperature/max tokens; endpoint/timeout apply to
that agent's own client). Secrets are never stored here; the model endpoint must
be a loopback/private host unless ODYSSEUS_ALLOWED_MODEL_HOSTS lists it.
"""

import ipaddress
import json
import os
from datetime import datetime, timezone
from urllib.parse import urlparse

import aiohttp

from app.models.llama_client import LlamaClient

PROVIDERS = {"llama.cpp"}
LIMITS = {
    "temperature": (0.0, 2.0),
    "max_tokens": (16, 8192),
    "timeout_seconds": (30, 1800),
}
EDITABLE = {"provider", "endpoint", "model_label", "temperature", "max_tokens", "timeout_seconds"}


class SettingsError(ValueError):
    pass


def _host_allowed(host: str) -> bool:
    if host in {"localhost"}:
        return True
    extra = {h.strip().lower() for h in os.getenv("ODYSSEUS_ALLOWED_MODEL_HOSTS", "").split(",") if h.strip()}
    if host.lower() in extra:
        return True
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        return False
    return address.is_loopback or address.is_private


class SettingsManager:
    def __init__(self, database, agent_manager, default_client: LlamaClient, audit=None):
        self.database = database
        self.agent_manager = agent_manager
        self.default_client = default_client
        self.audit = audit

    async def initialize(self) -> int:
        await self.database.execute(
            """CREATE TABLE IF NOT EXISTS agent_settings (
                   agent TEXT PRIMARY KEY, settings TEXT NOT NULL, updated_at TEXT NOT NULL)"""
        )
        applied = 0
        for row in await self.database.fetch_all("SELECT agent, settings FROM agent_settings"):
            try:
                self._apply(row["agent"], json.loads(row["settings"]))
                applied += 1
            except Exception:
                continue
        return applied

    # ------------------------------------------------------------ validation
    @staticmethod
    def validate(changes: dict) -> dict:
        unknown = set(changes) - EDITABLE
        if unknown:
            raise SettingsError(f"Unknown setting(s): {sorted(unknown)}.")
        clean: dict = {}
        if "provider" in changes:
            if changes["provider"] not in PROVIDERS:
                raise SettingsError(f"provider must be one of {sorted(PROVIDERS)}.")
            clean["provider"] = changes["provider"]
        if "endpoint" in changes:
            endpoint = changes["endpoint"]
            if endpoint in (None, ""):
                clean["endpoint"] = None  # use the shared server
            else:
                parsed = urlparse(str(endpoint))
                if parsed.scheme not in {"http", "https"} or not parsed.hostname:
                    raise SettingsError("endpoint must be an http(s) URL.")
                if parsed.username or parsed.password:
                    raise SettingsError("endpoint must not embed credentials.")
                if not _host_allowed(parsed.hostname):
                    raise SettingsError(
                        f"Host {parsed.hostname!r} is not allowed. Use a loopback/private address "
                        "or add it to ODYSSEUS_ALLOWED_MODEL_HOSTS."
                    )
                clean["endpoint"] = f"{parsed.scheme}://{parsed.netloc}"
        if "model_label" in changes:
            label = changes["model_label"]
            if label is not None and (not isinstance(label, str) or len(label) > 100):
                raise SettingsError("model_label must be text up to 100 characters.")
            clean["model_label"] = label
        for key, (low, high) in LIMITS.items():
            if key in changes:
                value = changes[key]
                if isinstance(value, bool) or not isinstance(value, (int, float)):
                    raise SettingsError(f"{key} must be a number.")
                if not low <= value <= high:
                    raise SettingsError(f"{key} must be between {low} and {high}.")
                clean[key] = float(value) if key == "temperature" else int(value)
        return clean

    # --------------------------------------------------------------- reading
    def _agent(self, name: str):
        agent = self.agent_manager.agents.get(name.lower())
        if agent is None:
            raise KeyError(name)
        return agent

    async def stored(self, name: str) -> dict:
        row = await self.database.fetch_one("SELECT settings FROM agent_settings WHERE agent = ?", (name.lower(),))
        return json.loads(row["settings"]) if row else {}

    async def get(self, name: str) -> dict:
        agent = self._agent(name)
        saved = await self.stored(name)
        return {
            "agent": agent.name,
            "provider": saved.get("provider", "llama.cpp"),
            "endpoint": saved.get("endpoint") or self.default_client.base_url,
            "uses_shared_endpoint": not saved.get("endpoint"),
            "model_label": saved.get("model_label"),
            "temperature": agent.temperature,
            "max_tokens": agent.max_tokens,
            "timeout_seconds": int(agent.model_client.timeout.total or 0),
            "overridden": sorted(saved),
        }

    async def list_agents(self) -> "list[dict]":
        return [await self.get(a.name) for a in self.agent_manager.agents.values()]

    # -------------------------------------------------------------- applying
    def _apply(self, name: str, settings: dict) -> None:
        agent = self._agent(name)
        if "temperature" in settings:
            agent.temperature = settings["temperature"]
        if "max_tokens" in settings:
            agent.max_tokens = settings["max_tokens"]
        endpoint = settings.get("endpoint")
        timeout = settings.get("timeout_seconds")
        if endpoint or timeout:
            agent.model_client = LlamaClient(
                base_url=endpoint or self.default_client.base_url,
                timeout=timeout or int(self.default_client.timeout.total or 600),
            )
        else:
            agent.model_client = self.default_client

    async def update(self, name: str, changes: dict, actor: str = "api") -> dict:
        self._agent(name)
        clean = self.validate(changes)
        if not clean:
            raise SettingsError("No settings supplied.")
        merged = {**await self.stored(name), **clean}
        merged = {k: v for k, v in merged.items() if v is not None}
        await self.database.execute(
            "INSERT INTO agent_settings (agent, settings, updated_at) VALUES (?, ?, ?) "
            "ON CONFLICT(agent) DO UPDATE SET settings = excluded.settings, updated_at = excluded.updated_at",
            (name.lower(), json.dumps(merged), datetime.now(timezone.utc).isoformat()),
        )
        self._apply(name, merged)
        if self.audit:
            await self.audit.record("settings", "agent_settings_updated",
                                    {"agent": name, "changed": sorted(clean)}, actor)
        return await self.get(name)

    async def reset(self, name: str, actor: str = "api") -> dict:
        agent = self._agent(name)
        await self.database.execute("DELETE FROM agent_settings WHERE agent = ?", (name.lower(),))
        agent.model_client = self.default_client
        fresh = type(agent)(self.default_client)
        agent.temperature, agent.max_tokens = fresh.temperature, fresh.max_tokens
        if self.audit:
            await self.audit.record("settings", "agent_settings_reset", {"agent": name}, actor)
        return await self.get(name)

    # --------------------------------------------------- model server context
    async def model_info(self, session: aiohttp.ClientSession) -> dict:
        """Report what the model server says about itself. Never invented."""
        base = self.default_client.base_url
        info = {"endpoint": base, "reachable": False, "context_window": None,
                "model": None, "note": None}
        try:
            timeout = aiohttp.ClientTimeout(total=5)
            async with session.get(f"{base}/props", timeout=timeout) as response:
                if response.status == 200:
                    data = await response.json()
                    settings = data.get("default_generation_settings", {})
                    info["context_window"] = settings.get("n_ctx") or data.get("n_ctx")
                    info["model"] = data.get("model_alias") or data.get("model_path")
                    info["reachable"] = True
            if not info["reachable"]:
                async with session.get(f"{base}/v1/models", timeout=timeout) as response:
                    if response.status == 200:
                        data = await response.json()
                        models = data.get("data") or []
                        info["model"] = models[0].get("id") if models else None
                        info["reachable"] = True
        except (aiohttp.ClientError, TimeoutError, ValueError):
            info["note"] = "Could not reach the model server."
        if info["reachable"] and info["context_window"] is None:
            info["note"] = "The server did not report its context size."
        elif info["context_window"]:
            info["note"] = (
                "Context size is the server's configured -c value; changing it requires "
                "restarting llama-server (scripts/model-start.sh)."
            )
        return info
