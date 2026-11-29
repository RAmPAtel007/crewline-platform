"""Builds the human-readable markdown report for a finished (or paused) run.

Deterministic: no LLM call, so it works in mock mode and costs nothing.
"""
import re
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple

from app.schemas.task import TaskResponse

STATUS_LABELS = {
    "SUCCESS": "Succeeded",
    "FAILED": "Failed",
    "ROLLED_BACK": "Rolled back",
    "CANCELLED": "Stopped",
    "BLOCKED": "Blocked by input guardrail",
    "WAITING_APPROVAL": "Waiting for human review",
    "RUNNING": "Running",
    "PENDING": "Queued",
}


def summarize_diff(diff: str) -> List[Tuple[str, int, int]]:
    """(file, lines added, lines removed) for each file in a unified diff."""
    files: List[Tuple[str, int, int]] = []
    current: Optional[List[Any]] = None
    for line in (diff or "").splitlines():
        header = re.match(r"^diff --git a/(.+?) b/(.+)$", line)
        if header:
            current = [header.group(2), 0, 0]
            files.append(current)  # type: ignore[arg-type]
            continue
        if current is None or line.startswith(("+++", "---")):
            continue
        if line.startswith("+"):
            current[1] += 1
        elif line.startswith("-"):
            current[2] += 1
    return [(f, a, r) for f, a, r in files]


def _duration(start: Optional[str], end: Optional[str]) -> str:
    try:
        seconds = (datetime.fromisoformat(end) - datetime.fromisoformat(start)).total_seconds()  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return "-"
    if seconds < 60:
        return f"{seconds:.0f}s"
    return f"{int(seconds // 60)}m {int(seconds % 60)}s"


def _cell(text: Any) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def build_run_report(task: TaskResponse, state: Optional[Dict[str, Any]] = None) -> str:
    state = state or {}
    out: List[str] = ["# Crewline run report", ""]

    # Summary
    out += [
        "| | |",
        "|---|---|",
        f"| Status | **{STATUS_LABELS.get(task.status, task.status)}** |",
        f"| Task | {_cell(task.task_description)} |",
        f"| Repository | `{_cell(task.repo_path)}` |",
        f"| Attempts | {task.attempts} of {task.max_attempts} |",
    ]
    if task.revision_count:
        out.append(f"| Review rounds | {task.revision_count} revision(s) requested |")
    out += [
        f"| Started | {task.created_at} |",
        f"| Duration | {_duration(task.created_at, task.completed_at)} |",
        "",
    ]
    if task.error_message and task.status != "SUCCESS":
        out += [f"> {task.error_message}", ""]

    # Input guardrail
    guard = task.guardrail or {}
    if guard:
        verdict = "Passed" if guard.get("allowed", True) else "Blocked"
        out += ["## Input guardrail", "", f"**{verdict}** (checked by: {guard.get('method', 'rules')})", ""]
        for check in guard.get("checks", []):
            mark = "✅" if check.get("passed") else ("⚠️" if check.get("severity") == "warning" else "⛔")
            out.append(f"- {mark} **{check.get('name')}**: {check.get('message', '')}")
        out.append("")

    # Plan
    if state.get("plan") or task.subagents:
        out += ["## Plan", ""]
        if state.get("task_archetype"):
            out.append(f"Task type: `{state['task_archetype']}`")
            out.append("")
        if state.get("plan"):
            out += [str(state["plan"]).strip(), ""]
        for sa in task.subagents or []:
            out.append(f"- **{sa.get('name', sa.get('id'))}** ({sa.get('role', 'agent')}): {sa.get('goal', '')}")
        if task.subagents:
            out.append("")

    # Research (MCP)
    research = task.research or {}
    if research:
        out += ["## Research (MCP tools)", ""]
        if research.get("skipped"):
            out += [f"Skipped: {research.get('reason', 'not needed')}", ""]
        else:
            for call in research.get("tool_calls", []):
                status = "ok" if call.get("ok") else "failed"
                server = f" on `{call['server']}`" if call.get("server") else ""
                out.append(f"- `{call.get('tool')}`{server} ({status}): {call.get('args', '')}")
            if state.get("research_notes"):
                out += ["", str(state["research_notes"]).strip()]
            out.append("")

    # Changes
    files = summarize_diff(task.applied_patch or "")
    out += ["## Changes", ""]
    if files:
        out += ["| File | Added | Removed |", "|---|---:|---:|"]
        out += [f"| `{_cell(f)}` | +{a} | -{r} |" for f, a, r in files]
    else:
        out.append("No file changes recorded.")
    out.append("")

    # Security review
    review = task.review_report or {}
    if review:
        out += ["## Security review", "", f"Risk level: **{review.get('risk_level', 'SAFE')}** (score {review.get('score', 100)}/100)", ""]
        for issue in (review.get("issues") or [])[:10]:
            where = f" in `{issue['file']}`" if issue.get("file") else ""
            out.append(f"- **{issue.get('severity', '')}** {issue.get('message', '')}{where}")
        out.append("")

    # Human review
    if task.approval_reason or task.feedback_history:
        out += ["## Human review", ""]
        if task.approval_reason:
            out += [f"Gate: {task.approval_reason}", ""]
        for item in task.feedback_history:
            out.append(f"- Round {item.get('round')}: changes requested: \"{item.get('feedback', '')}\"")
        if task.feedback_history:
            out.append("")

    # Tests
    if task.test_output:
        passed = task.status == "SUCCESS"
        tail = "\n".join(task.test_output.strip().splitlines()[-40:])
        out += ["## Tests", "", f"**{'Passed' if passed else 'Did not pass'}**", "", "```text", tail, "```", ""]

    # LLM usage
    usage = task.usage or {}
    if usage:
        out += ["## LLM usage", ""]
        out.append(f"- Calls: {usage.get('llm_calls', 0)}")
        out.append(f"- Tokens: {usage.get('total_tokens', 0):,} (input {usage.get('input_tokens', 0):,}, output {usage.get('output_tokens', 0):,})")
        if usage.get("llm_call_budget"):
            out.append(f"- Budget: {usage['llm_call_budget']} calls{' (used up)' if usage.get('budget_exhausted') else ''}")
        out.append("")

    return "\n".join(out).rstrip() + "\n"
