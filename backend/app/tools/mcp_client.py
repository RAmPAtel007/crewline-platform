"""MCP (Model Context Protocol) client for Crewline agents.

Servers are declared in a JSON file (default: backend/mcp_servers.json):

    {"servers": {
        "tavily": {"transport": "streamable_http",
                   "url": "https://mcp.tavily.com/mcp/?tavilyApiKey=${TAVILY_API_KEY}"},
        "crewline": {"transport": "stdio", "command": "${PYTHON}",
                     "args": ["-m", "app.mcp_server"], "cwd": "${BACKEND_DIR}"}
    }}

`${VAR}` is filled from the environment or backend/.env, so keys stay out of the
file; a server whose variables are missing is reported as disabled instead of
failing. Each server is probed on its own, so one broken server never hides
another's tools. MCP is async; `run_sync` runs coroutines on a private event
loop in a helper thread, which works from LangGraph worker threads and keeps
subprocess spawning off uvicorn's loop (a selector loop on Windows can't spawn).
"""
import asyncio
import contextvars
import json
import logging
import os
import re
import shutil
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Awaitable, Dict, List, Optional, Tuple, TypeVar

from app.config import settings

logger = logging.getLogger("crewline.mcp")

T = TypeVar("T")
BACKEND_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = BACKEND_DIR / "mcp_servers.json"
STATUS_CACHE_SECONDS = 60
_VAR_PATTERN = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")
SUPPORTED_TRANSPORTS = {"stdio", "streamable_http", "sse"}


def run_sync(coro: Awaitable[T], timeout: Optional[float] = None) -> T:
    """Run a coroutine to completion from synchronous code.

    Uses a fresh event loop (Proactor on Windows, so stdio servers can spawn)
    in a helper thread and carries over contextvars such as the usage meter.
    """
    ctx = contextvars.copy_context()
    outcome: Dict[str, Any] = {}

    def _runner() -> None:
        loop = asyncio.ProactorEventLoop() if sys.platform == "win32" else asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            outcome["value"] = ctx.run(loop.run_until_complete, coro)
        except BaseException as exc:  # re-raised in the caller's thread
            outcome["error"] = exc
        finally:
            loop.close()

    thread = threading.Thread(target=_runner, name="crewline-mcp", daemon=True)
    thread.start()
    thread.join(timeout)
    if thread.is_alive():
        raise TimeoutError(f"MCP operation did not finish within {timeout:.0f}s")
    if "error" in outcome:
        raise outcome["error"]
    return outcome["value"]


def _env_values() -> Dict[str, str]:
    """Environment variables plus values from the backend .env files (env wins)."""
    values: Dict[str, str] = {}
    try:
        from dotenv import dotenv_values

        for candidate in (BACKEND_DIR / ".env", BACKEND_DIR.parent / ".env", Path(".env")):
            if candidate.is_file():
                for key, val in dotenv_values(candidate).items():
                    if val is not None:
                        values.setdefault(key, val)
    except ImportError:
        pass
    values.update(os.environ)
    values.setdefault("PYTHON", sys.executable)
    values.setdefault("BACKEND_DIR", str(BACKEND_DIR))
    return values


def _expand(value: Any, env: Dict[str, str], missing: List[str]) -> Any:
    """Fill ${VAR} placeholders recursively, recording any that are unset."""
    if isinstance(value, str):
        def repl(match: re.Match) -> str:
            name = match.group(1)
            if env.get(name):
                return env[name]
            missing.append(name)
            return ""
        return _VAR_PATTERN.sub(repl, value)
    if isinstance(value, list):
        return [_expand(v, env, missing) for v in value]
    if isinstance(value, dict):
        return {k: _expand(v, env, missing) for k, v in value.items()}
    return value


@dataclass
class ServerSpec:
    name: str
    transport: str
    description: str = ""
    enabled: bool = True
    disabled_reason: Optional[str] = None
    connection: Dict[str, Any] = field(default_factory=dict)
    allowed_tools: Optional[List[str]] = None
    research: bool = True  # offer this server's tools to the research agent

    @property
    def usable(self) -> bool:
        return self.enabled and not self.disabled_reason

    def public(self) -> Dict[str, Any]:
        target = self.connection.get("url") or " ".join(
            [str(self.connection.get("command", ""))] + [str(a) for a in self.connection.get("args", [])]
        ).strip()
        # Never echo query strings: they often carry API keys.
        target = re.sub(r"\?.*$", "?…", target)
        return {
            "name": self.name,
            "transport": self.transport,
            "description": self.description,
            "enabled": self.enabled,
            "research": self.research,
            "target": target,
        }


def config_path() -> Path:
    return Path(settings.MCP_CONFIG_PATH) if settings.MCP_CONFIG_PATH else DEFAULT_CONFIG_PATH


def load_server_specs(path: Optional[Path] = None) -> List[ServerSpec]:
    """Parse the server file into specs with resolved connection settings."""
    path = path or config_path()
    if not path.is_file():
        return []
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        logger.error(f"Could not read MCP config {path}: {e}")
        return []

    env = _env_values()
    specs: List[ServerSpec] = []
    for name, cfg in (raw.get("servers") or {}).items():
        if not isinstance(cfg, dict):
            continue
        transport = str(cfg.get("transport", "stdio")).replace("-", "_")
        spec = ServerSpec(
            name=name,
            transport=transport,
            description=str(cfg.get("description", "")),
            enabled=bool(cfg.get("enabled", True)),
            allowed_tools=cfg.get("allowed_tools"),
            research=bool(cfg.get("research", True)),
        )
        if transport not in SUPPORTED_TRANSPORTS:
            spec.disabled_reason = f"Unsupported transport '{transport}'."
            specs.append(spec)
            continue

        missing: List[str] = []
        if transport == "stdio":
            command = _expand(cfg.get("command", ""), env, missing)
            conn: Dict[str, Any] = {
                "transport": "stdio",
                "command": command,
                "args": _expand(cfg.get("args", []), env, missing),
            }
            # Only the server's own variables: the MCP SDK adds a minimal safe base
            # (PATH, SYSTEMROOT, ...), so our API keys never leak to third-party servers.
            if cfg.get("env"):
                conn["env"] = _expand(cfg["env"], env, missing)
            if cfg.get("cwd"):
                conn["cwd"] = _expand(cfg["cwd"], env, missing)
            if command and not (Path(command).is_file() or shutil.which(command)):
                spec.disabled_reason = f"Command not found: {command}"
        else:
            conn = {"transport": transport, "url": _expand(cfg.get("url", ""), env, missing)}
            if cfg.get("headers"):
                conn["headers"] = _expand(cfg["headers"], env, missing)
        if missing:
            spec.disabled_reason = "Missing environment variable(s): " + ", ".join(sorted(set(missing)))
        spec.connection = conn
        specs.append(spec)
    return specs


class MCPRegistry:
    """Discovers MCP servers, reports their health and hands out their tools."""

    def __init__(self) -> None:
        self._status: Dict[str, Dict[str, Any]] = {}
        self._status_at = 0.0
        self._lock = threading.Lock()

    def specs(self) -> List[ServerSpec]:
        return load_server_specs() if settings.MCP_ENABLED else []

    def usable_specs(self, research_only: bool = False) -> List[ServerSpec]:
        return [s for s in self.specs() if s.usable and (s.research or not research_only)]

    async def _server_tools(self, spec: ServerSpec) -> List[Any]:
        from langchain_mcp_adapters.client import MultiServerMCPClient

        client = MultiServerMCPClient({spec.name: spec.connection})
        tools = await asyncio.wait_for(
            client.get_tools(server_name=spec.name), timeout=settings.MCP_TOOL_TIMEOUT_SECONDS
        )
        if spec.allowed_tools is not None:
            allowed = set(spec.allowed_tools)
            tools = [t for t in tools if t.name in allowed]
        for tool in tools:
            tool.metadata = {**(tool.metadata or {}), "mcp_server": spec.name}
        return tools

    async def aget_tools(
        self, server_names: Optional[List[str]] = None, research_only: bool = False
    ) -> Tuple[List[Any], Dict[str, str]]:
        """Tools from every usable server; returns (tools, {server: error}) for failures."""
        tools: List[Any] = []
        errors: Dict[str, str] = {}
        seen: set = set()
        for spec in self.usable_specs(research_only=research_only):
            if server_names and spec.name not in server_names:
                continue
            try:
                for tool in await self._server_tools(spec):
                    if tool.name not in seen:  # first server wins on a name clash
                        seen.add(tool.name)
                        tools.append(tool)
            except Exception as e:
                errors[spec.name] = f"{type(e).__name__}: {e}"
                logger.warning(f"MCP server '{spec.name}' unavailable: {errors[spec.name]}")
        return tools, errors

    async def _probe(self, spec: ServerSpec) -> Dict[str, Any]:
        info = spec.public()
        info["checked_at"] = time.time()
        if not spec.enabled:
            return {**info, "status": "disabled", "error": "Disabled in config.", "tools": []}
        if spec.disabled_reason:
            return {**info, "status": "unavailable", "error": spec.disabled_reason, "tools": []}
        try:
            tools = await self._server_tools(spec)
            return {
                **info,
                "status": "ok",
                "error": None,
                "tools": [{"name": t.name, "description": (t.description or "")[:240]} for t in tools],
            }
        except Exception as e:
            return {**info, "status": "error", "error": f"{type(e).__name__}: {e}"[:500], "tools": []}

    def list_servers(self, refresh: bool = False) -> List[Dict[str, Any]]:
        """Health and tool list for every configured server (cached briefly)."""
        with self._lock:
            fresh = time.time() - self._status_at < STATUS_CACHE_SECONDS
            if fresh and not refresh and self._status:
                return list(self._status.values())

        async def probe_all() -> List[Dict[str, Any]]:
            return list(await asyncio.gather(*(self._probe(s) for s in self.specs())))

        timeout = settings.MCP_TOOL_TIMEOUT_SECONDS + 10
        results = run_sync(probe_all(), timeout=timeout) if self.specs() else []
        with self._lock:
            self._status = {r["name"]: r for r in results}
            self._status_at = time.time()
        return results

    def summary(self) -> Dict[str, Any]:
        """Cheap counts for /health: no servers are contacted."""
        specs = self.specs()
        return {
            "enabled": settings.MCP_ENABLED,
            "config": str(config_path()),
            "servers_configured": len(specs),
            "servers_usable": sum(1 for s in specs if s.usable),
        }


_registry: Optional[MCPRegistry] = None


def get_mcp_registry() -> MCPRegistry:
    global _registry
    if _registry is None:
        _registry = MCPRegistry()
    return _registry
