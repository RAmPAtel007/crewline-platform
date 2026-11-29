"""Crewline's own MCP server.

Lets any MCP client (Claude Desktop, Cursor, another agent, or Crewline's own
research agent) use Crewline:

  Read-only code intelligence  crewline_file_tree, crewline_search_code,
                               crewline_find_symbols, crewline_read_file,
                               crewline_scan_diff, crewline_check_prompt
  Task control (needs the API) crewline_submit_task, crewline_task_status,
                               crewline_task_report, crewline_approve_task,
                               crewline_request_changes

Run it:
  python -m app.mcp_server                 # stdio (what MCP clients launch)
  python -m app.mcp_server --http          # streamable HTTP on 127.0.0.1:8765/mcp

Only folders under MCP_ALLOWED_ROOTS (default: the folder containing the
Crewline checkout) can be read or worked on. Task-control tools call the
running Crewline API at CREWLINE_API_URL.

stdout is the MCP channel in stdio mode, so nothing here may print to it.
"""
import argparse
import json
import logging
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Dict, List, Optional

from mcp.server.fastmcp import FastMCP

from app.config import settings
from app.tools.codebase_intelligence import CodebaseIntelligence
from app.tools.input_guardrails import run_rule_checks
from app.tools.security_scanner import scan_diff_security

logging.basicConfig(stream=sys.stderr, level=logging.WARNING)
logger = logging.getLogger("crewline.mcp_server")

CREWLINE_ROOT = Path(__file__).resolve().parents[2]

mcp = FastMCP(
    "Crewline",
    instructions=(
        "Tools for Crewline, an autonomous multi-agent coding platform. Use the read-only tools "
        "to explore a repository. Use crewline_submit_task to have Crewline's agents make a change; "
        "it pauses for review when require_approval is true, then approve or request changes."
    ),
)


def allowed_roots() -> List[Path]:
    raw = settings.MCP_ALLOWED_ROOTS or os.environ.get("MCP_ALLOWED_ROOTS")
    if raw:
        return [Path(p).expanduser().resolve() for p in raw.split(os.pathsep) if p.strip()]
    return [CREWLINE_ROOT.parent.resolve()]


def _repo(repo_path: str) -> Path:
    """Resolve a repository path and refuse anything outside the allowed roots."""
    path = Path(repo_path).expanduser()
    if not path.is_absolute():
        path = CREWLINE_ROOT / path
    path = path.resolve()
    if not any(path == root or root in path.parents for root in allowed_roots()):
        raise ValueError(f"'{repo_path}' is outside the folders this server may access ({', '.join(map(str, allowed_roots()))}).")
    if not path.is_dir():
        raise ValueError(f"Repository folder not found: {path}")
    return path


def _api(method: str, path: str, body: Optional[Dict[str, Any]] = None, raw: bool = False) -> Any:
    url = settings.CREWLINE_API_URL.rstrip("/") + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(url, data=data, method=method, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        detail = e.read().decode("utf-8", "replace")
        try:
            detail = json.loads(detail).get("detail", detail)
        except (ValueError, AttributeError):
            pass
        raise RuntimeError(f"Crewline API returned {e.code}: {detail}") from None
    except urllib.error.URLError as e:
        raise RuntimeError(f"Crewline API is not reachable at {settings.CREWLINE_API_URL} ({e.reason}). Start the backend first.") from None
    return payload if raw else json.loads(payload)


def _task_summary(task: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "task_id": task.get("task_id"),
        "status": task.get("status"),
        "attempts": task.get("attempts"),
        "approval_required": task.get("approval_required"),
        "approval_reason": task.get("approval_reason"),
        "revision_count": task.get("revision_count"),
        "error_message": task.get("error_message"),
        "usage": task.get("usage"),
        "patch_preview": (task.get("applied_patch") or "")[:3000],
    }


# --------------------------------------------------------------------------
# Read-only code intelligence
# --------------------------------------------------------------------------
@mcp.tool()
def crewline_file_tree(repo_path: str, max_depth: int = 3) -> str:
    """Show a repository's folder structure as an ASCII tree."""
    tree = CodebaseIntelligence(str(_repo(repo_path))).get_file_tree(max_depth=max(1, min(max_depth, 8)))
    return tree.get("ascii_tree") or json.dumps(tree, default=str)[:8000]


@mcp.tool()
def crewline_search_code(repo_path: str, query: str, is_regex: bool = False, limit: int = 20) -> List[Dict[str, Any]]:
    """Search the code in a repository for a keyword or regular expression."""
    intel = CodebaseIntelligence(str(_repo(repo_path)))
    return intel.search_codebase(query=query, is_regex=is_regex, case_sensitive=False, limit=max(1, min(limit, 100)))


@mcp.tool()
def crewline_find_symbols(repo_path: str, query: str, kind: Optional[str] = None, limit: int = 25) -> Any:
    """Find classes, functions and methods by name (kind: class, function, method, interface, type, struct)."""
    intel = CodebaseIntelligence(str(_repo(repo_path)))
    return intel.search_symbols(query=query, kind=kind, limit=max(1, min(limit, 100)))


@mcp.tool()
def crewline_read_file(repo_path: str, file_path: str, start_line: int = 1, end_line: Optional[int] = None) -> Dict[str, Any]:
    """Read a range of lines from a file inside the repository, with line numbers."""
    repo = _repo(repo_path)
    target = (repo / file_path.strip().lstrip("/\\")).resolve()
    if repo not in target.parents:
        raise ValueError("file_path must stay inside the repository.")
    return CodebaseIntelligence(str(repo)).read_file_snippet(
        rel_file_path=str(target.relative_to(repo)), start_line=max(1, start_line), end_line=end_line
    )


@mcp.tool()
def crewline_scan_diff(diff: str) -> Dict[str, Any]:
    """Scan a unified diff for leaked secrets and dangerous code (Crewline's reviewer agent)."""
    return scan_diff_security(diff)


@mcp.tool()
def crewline_check_prompt(task_description: str) -> Dict[str, Any]:
    """Run Crewline's input guardrail rules (prompt injection, harmful requests, leaked secrets) on a prompt."""
    return run_rule_checks(task_description).to_dict()


# --------------------------------------------------------------------------
# Task control (talks to the running Crewline API)
# --------------------------------------------------------------------------
@mcp.tool()
def crewline_submit_task(repo_path: str, task_description: str, require_approval: bool = True, max_attempts: int = 3) -> Dict[str, Any]:
    """Queue a coding task for Crewline's agents. With require_approval the change pauses for review."""
    task = _api("POST", "/api/tasks", {
        "repo_path_or_url": str(_repo(repo_path)),
        "task_description": task_description,
        "require_approval": require_approval,
        "max_attempts": max(1, min(max_attempts, 10)),
    })
    return _task_summary(task)


@mcp.tool()
def crewline_task_status(task_id: str) -> Dict[str, Any]:
    """Current status of a Crewline task, including its proposed patch while it waits for review."""
    return _task_summary(_api("GET", f"/api/tasks/{task_id}"))


@mcp.tool()
def crewline_task_report(task_id: str) -> str:
    """Markdown report of a task: guardrail, plan, research, changes, review, tests and LLM usage."""
    return _api("GET", f"/api/tasks/{task_id}/report", raw=True)


@mcp.tool()
def crewline_approve_task(task_id: str) -> Dict[str, Any]:
    """Approve a task that is waiting for review so its change is applied and tested."""
    return _task_summary(_api("POST", f"/api/tasks/{task_id}/approve", {}))


@mcp.tool()
def crewline_request_changes(task_id: str, feedback: str) -> Dict[str, Any]:
    """Send a waiting task back to the coder with feedback; the revision pauses for review again."""
    return _task_summary(_api("POST", f"/api/tasks/{task_id}/revise", {"feedback": feedback}))


def main() -> None:
    parser = argparse.ArgumentParser(description="Crewline MCP server")
    parser.add_argument("--http", action="store_true", help="serve streamable HTTP instead of stdio")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    if args.http:
        mcp.settings.host = "127.0.0.1"
        mcp.settings.port = args.port
        mcp.run(transport="streamable-http")
    else:
        mcp.run(transport="stdio")


if __name__ == "__main__":
    main()
