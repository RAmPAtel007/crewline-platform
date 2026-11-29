import re
import sys
import json
import uuid
import logging
import threading
import subprocess
from pathlib import Path
from datetime import datetime, timezone
from typing import Dict, Optional, Any, Set
from rich.console import Console

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from fastapi import BackgroundTasks
from app.orchestrator.state import CrewlineState
from app.orchestrator.graph import build_crewline_graph
from app.schemas.task import TaskRequest, TaskResponse, StepRecord
from app.tools.git_tools import (
    ensure_git_repo,
    get_git_diff,
    rollback_repo,
    apply_unified_diff,
    wipe_repo_contents,
    delete_folder_by_task,
    resolve_repo_path,
)
from app.tools.approval_evaluator import (
    is_delete_all_request,
    is_delete_folder_request,
    is_composite_wipe_and_create,
)
from app.db.convex_client import convex_service
from app.config import settings
from app.orchestrator.store import PersistentDict, CancellationSet, get_store, json_default
from app.orchestrator.liveness import tracker
from app.orchestrator.report import build_run_report
from app.tools.llm_usage import track_usage

logger = logging.getLogger("crewline.runner")
console = Console(force_terminal=False)

def safe_print(*args, **kwargs):
    try:
        console.print(*args, **kwargs)
    except Exception:
        try:
            print(*(str(a) for a in args))
        except Exception:
            pass

def safe_rule(*args, **kwargs):
    try:
        console.rule(*args, **kwargs)
    except Exception:
        pass

def _encode_task(task: TaskResponse):
    return task.model_dump_json(), task.status


def _decode_task(raw: str) -> TaskResponse:
    return TaskResponse.model_validate_json(raw)


def _encode_json(value: Any):
    return json.dumps(value, default=json_default), None


def _decode_session(raw: str) -> Dict[str, Any]:
    data = json.loads(raw)
    commits = data.get("turn_commits")
    if isinstance(commits, dict):  # JSON turns int turn numbers into strings
        data["turn_commits"] = {int(k) if str(k).isdigit() else k: v for k, v in commits.items()}
    return data


# Durable registries (SQLite-backed, so they survive backend restarts and are
# shared with standalone worker processes). They behave like dicts; after
# mutating a stored object in place, call .save(key) to persist the change.
TASKS_DB: PersistentDict = PersistentDict("task", _encode_task, _decode_task)
STATES_DB: PersistentDict = PersistentDict("state", _encode_json, json.loads)
SESSIONS_DB: PersistentDict = PersistentDict("session", _encode_json, _decode_session)
CANCELLED_TASKS = CancellationSet()
_SESSION_LOCK = threading.RLock()

TERMINAL_TASK_STATUSES = ("SUCCESS", "FAILED", "ROLLED_BACK", "CANCELLED", "BLOCKED")


def convex_status(status: str) -> str:
    """Convex's run schema has no BLOCKED status: a guardrail block is stored as FAILED."""
    return "FAILED" if status == "BLOCKED" else status


def _resolve_task_id(task_id: str) -> str:
    """Accept either a Crewline task id or the run's Convex id."""
    if task_id in TASKS_DB:
        return task_id
    for tid, t in TASKS_DB.items():
        if t.convex_run_id == task_id:
            return tid
    raise ValueError(f"Task '{task_id}' not found in active tasks.")


def _publish_report(task_id: str, task: TaskResponse, state: Optional[Dict[str, Any]]) -> None:
    """Build the markdown run report, store it on the task and, when final, in Convex."""
    try:
        task.report = build_run_report(task, state or {})
    except Exception as e:  # a report must never break a run
        logger.warning(f"Could not build report for {task_id}: {e}")
        return
    TASKS_DB[task_id] = task
    if task.convex_run_id and task.status in TERMINAL_TASK_STATUSES:
        convex_service.add_step(
            run_id=task.convex_run_id,
            step_number=len(task.steps) + 1,
            node_name="report",
            status="completed",
            details={"markdown": task.report, "usage": task.usage, "status": task.status},
            timestamp=datetime.now(timezone.utc).isoformat(),
        )


def is_task_cancelled(
    task_id: Optional[str] = None,
    convex_run_id: Optional[str] = None,
    session_id: Optional[str] = None,
) -> bool:
    """Checks if a task, run, or session has received a stop/cancel signal."""
    if task_id and task_id in CANCELLED_TASKS:
        return True
    if convex_run_id and convex_run_id in CANCELLED_TASKS:
        return True
    if session_id and session_id in CANCELLED_TASKS:
        return True
    return False


def stop_task_execution(
    task_id: Optional[str] = None,
    convex_run_id: Optional[str] = None,
    session_id: Optional[str] = None,
    repo_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Halts execution of an active task, marks status as CANCELLED, and rolls back uncommitted changes."""
    logger.info(f"Stop command received: task_id={task_id}, convex_run_id={convex_run_id}, session_id={session_id}")
    now_iso = datetime.now(timezone.utc).isoformat()

    if task_id:
        CANCELLED_TASKS.add(task_id)
    if convex_run_id:
        CANCELLED_TASKS.add(convex_run_id)
    if session_id:
        CANCELLED_TASKS.add(session_id)

    # Jobs still waiting in the queue are cancelled outright: they never touched the repo.
    queued_task_ids: Set[str] = set()
    try:
        cancelled_jobs = get_store().cancel_queued_jobs(task_id, convex_run_id, session_id)
    except Exception as e:
        logger.warning(f"Could not cancel queued jobs: {e}")
        cancelled_jobs = []
    for job in cancelled_jobs:
        queued_task_ids.add(job["task_id"])
        queued_task = TASKS_DB.get(job["task_id"])
        if queued_task and queued_task.status not in TERMINAL_TASK_STATUSES:
            queued_task.status = "CANCELLED"
            queued_task.error_message = "Execution stopped by user."
            queued_task.completed_at = now_iso
            TASKS_DB.save(job["task_id"])
        if job.get("convex_run_id"):
            convex_service.update_run_status(
                run_id=job["convex_run_id"],
                status="CANCELLED",
                error_message="Execution stopped by user.",
                completed_at=now_iso,
            )

    matched_task = None
    if task_id and task_id in TASKS_DB:
        matched_task = TASKS_DB[task_id]
    elif convex_run_id:
        for t in TASKS_DB.values():
            if t.convex_run_id == convex_run_id:
                matched_task = t
                break
    elif session_id:
        for t in TASKS_DB.values():
            if t.session_id == session_id and t.status in ("RUNNING", "PENDING", "WAITING_APPROVAL"):
                matched_task = t
                break

    if matched_task:
        matched_task.status = "CANCELLED"
        matched_task.error_message = "Execution stopped by user."
        matched_task.completed_at = now_iso
        TASKS_DB.save(matched_task.task_id)
        repo_path = repo_path or matched_task.repo_path

    # Update Convex status
    target_convex_id = convex_run_id or (matched_task.convex_run_id if matched_task else None)
    if target_convex_id:
        convex_service.update_run_status(
            run_id=target_convex_id,
            status="CANCELLED",
            error_message="Execution stopped by user.",
            completed_at=now_iso,
        )

    # Clean uncommitted working tree changes in repo if needed. Skip it when the
    # stopped task never started: another task may be running in that repo.
    stopped_before_start = bool(matched_task and matched_task.task_id in queued_task_ids)
    if repo_path and Path(repo_path).exists() and not stopped_before_start:
        try:
            target_p = Path(repo_path).resolve()
            status_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(target_p), capture_output=True, text=True)
            if status_res.stdout.strip():
                logger.info(f"Rolling back uncommitted files in '{repo_path}' following user stop request...")
                subprocess.run(["git", "checkout", "."], cwd=str(target_p), capture_output=True)
                subprocess.run(["git", "clean", "-fd"], cwd=str(target_p), capture_output=True)
        except Exception as e:
            logger.warning(f"Could not clean workspace on stop: {e}")

    return {
        "success": True,
        "message": "Execution halted successfully.",
        "status": "CANCELLED",
        "task_id": matched_task.task_id if matched_task else task_id,
        "convex_run_id": target_convex_id,
    }


def init_task_run(
    request: TaskRequest,
    task_id: Optional[str] = None,
    queued: bool = False,
) -> tuple[TaskResponse, CrewlineState, str]:
    """Initializes task records, Convex run tracking, and validates the git repo.

    With queued=True the task is left PENDING for a worker to pick up instead of
    being marked RUNNING straight away.
    """
    task_id = task_id or f"task-{uuid.uuid4().hex[:8]}"
    start_time = datetime.now(timezone.utc).isoformat()

    # Resolve or initialize continuous workspace session
    session_id = request.session_id
    with _SESSION_LOCK:
        if session_id and session_id in SESSIONS_DB:
            sess = SESSIONS_DB[session_id]
            if not request.repo_path_or_url or request.repo_path_or_url.strip() == "":
                request.repo_path_or_url = sess["repo_path"]
            session_turn = sess.get("turn", 0) + 1
            sess["turn"] = session_turn
            conv_history = list(sess.get("conversation_history", []))
            SESSIONS_DB.save(session_id)
        else:
            session_id = session_id or f"sess-{uuid.uuid4().hex[:8]}"
            session_turn = 1
            SESSIONS_DB[session_id] = {
                "session_id": session_id,
                "repo_path": request.repo_path_or_url,
                "turn": 1,
                "conversation_history": [],
                "applied_patches": [],
                "turn_commits": {},
            }
            conv_history = []
    request.session_id = session_id
    # A stop pressed earlier in this session must not cancel this new turn.
    CANCELLED_TASKS.discard(session_id)

    # Clean and normalize repo path or URL
    cleaned_repo = str(request.repo_path_or_url or "").strip().strip('"').strip("'")
    if cleaned_repo and not cleaned_repo.startswith("http://") and not cleaned_repo.startswith("https://") and not cleaned_repo.startswith("git@"):
        try:
            cleaned_repo = str(resolve_repo_path(cleaned_repo))
        except Exception:
            pass
    request.repo_path_or_url = cleaned_repo

    safe_rule(f"[bold cyan]🚀 Starting Crewline Task: {task_id} (Session {session_id} Turn {session_turn})[/bold cyan]")
    safe_print(f"[bold]Target Repository:[/bold] {request.repo_path_or_url}")
    safe_print(f"[bold]Task Prompt:[/bold] {request.task_description}")
    safe_print(f"[bold]Target Type:[/bold] {request.target_type}")
    safe_print(f"[bold]Max Attempts:[/bold] {request.max_attempts}")

    # 1. Initialize Run in Convex Database
    convex_run_id = convex_service.create_run(
        task_description=request.task_description,
        repo_url=request.repo_path_or_url,
        target_type=request.target_type,
        max_attempts=request.max_attempts,
        model_name=request.model_name or settings.CODER_MODEL,
        session_id=session_id,
        session_turn=session_turn,
        user_id=getattr(request, "user_id", None),
    )

    if convex_run_id:
        safe_print(f"[bold green]✔ Synced with Convex Cloud Run ID:[/bold green] {convex_run_id}")

    # 2. Initialize Git baseline
    try:
        initial_commit = ensure_git_repo(request.repo_path_or_url)

        # Pre-task Git Sync: check git diff first, then pull latest changes if remote is configured
        try:
            from app.tools.github_tools import get_repo_remote_url, pull_from_remote
            remote_url = get_repo_remote_url(request.repo_path_or_url)
            diff_check = get_git_diff(request.repo_path_or_url) or ""
            if remote_url:
                if not diff_check.strip():
                    safe_print(f"[bold cyan]🔍 Checked git diff: clean. Auto-pulling latest changes from {remote_url}...[/bold cyan]")
                    pull_res = pull_from_remote(request.repo_path_or_url)
                    if pull_res.get("success"):
                        safe_print(f"[bold green]✔ Successfully pulled latest commits from {remote_url}[/bold green]")
                        if convex_run_id:
                            convex_service.add_step(
                                run_id=convex_run_id,
                                step_number=1,
                                node_name="git_pull",
                                status="completed",
                                details={
                                    "action": "git_pull",
                                    "remote_url": remote_url,
                                    "message": f"Working tree clean. Successfully pulled latest updates from {remote_url}"
                                },
                                timestamp=datetime.now(timezone.utc).isoformat()
                            )
                else:
                    console.print(f"[bold yellow]⚠ Working tree has uncommitted local changes. Skipping auto-pull to prevent conflict.[/bold yellow]")
        except Exception as sync_err:
            logger.warning(f"Pre-task git sync check error: {sync_err}")
    except Exception as e:
        err_msg = f"Failed to initialize target git workspace: {str(e)}"
        logger.error(err_msg)
        completed_time = datetime.now(timezone.utc).isoformat()
        response = TaskResponse(
            task_id=task_id,
            convex_run_id=convex_run_id,
            status="FAILED",
            repo_path=request.repo_path_or_url,
            task_description=request.task_description,
            target_type=request.target_type,
            attempts=0,
            max_attempts=request.max_attempts,
            error_message=err_msg,
            created_at=start_time,
            completed_at=completed_time,
        )
        TASKS_DB[task_id] = response
        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status="FAILED",
                error_message=err_msg,
                completed_at=completed_time,
            )
        return response, {}, start_time

    # 3. Update Convex status to RUNNING (queued runs stay PENDING until a worker claims them)
    if convex_run_id and not queued:
        convex_service.update_run_status(run_id=convex_run_id, status="RUNNING")

    # 4. Prepare initial state
    initial_state: CrewlineState = {
        "task_id": task_id,
        "convex_run_id": convex_run_id,
        "repo_path": request.repo_path_or_url,
        "task_description": request.task_description,
        "target_type": request.target_type,
        "model_name": request.model_name or settings.CODER_MODEL,
        "initial_commit": initial_commit,
        "file_context": {},
        "attempts": 0,
        "max_attempts": request.max_attempts,
        "status": "RUNNING",
        "current_diff": "",
        "patch_error": None,
        "test_passed": False,
        "test_output": "",
        "history": [],
        "steps": [],
        "plan": None,
        "approval_required": False,
        "approval_reason": None,
        "review_report": None,
        "error_message": None,
        "subagents": None,
        "subagent_artifacts": {},
        "is_multi_agent": False,
        "codebase_index": None,
        "session_id": session_id,
        "session_turn": session_turn,
        "conversation_history": conv_history,
        "task_archetype": None,
        "requires_testing": True,
        "requires_review": True,
        "guardrail": None,
        "require_approval": bool(getattr(request, "require_approval", False)),
        "human_feedback": None,
        "feedback_history": [],
        "revision_count": 0,
        "research": None,
        "research_notes": None,
        "usage": None,
    }

    initial_response = TaskResponse(
        task_id=task_id,
        convex_run_id=convex_run_id,
        session_id=session_id,
        status="PENDING" if queued else "RUNNING",
        repo_path=request.repo_path_or_url,
        task_description=request.task_description,
        target_type=request.target_type,
        attempts=0,
        max_attempts=request.max_attempts,
        applied_patch=None,
        test_output=None,
        steps=[],
        approval_required=False,
        approval_reason=None,
        created_at=start_time,
        completed_at=None,
        error_message=None,
        require_approval=bool(getattr(request, "require_approval", False)),
    )

    TASKS_DB[task_id] = initial_response
    STATES_DB[task_id] = initial_state
    return initial_response, initial_state, start_time


def auto_push_if_requested(
    repo_path: str,
    task_description: str,
    convex_run_id: Optional[str] = None,
    step_count: int = 1,
    chosen_branch: Optional[str] = None,
) -> Optional[Dict[str, Any]]:
    """
    Automatically commits passing changes to git and pushes to remote repository
    when the task command requests it (e.g. 'push', 'create repo', 'open pr').
    """
    import os
    import subprocess
    from pathlib import Path
    from app.tools.github_tools import (
        get_repo_remote_url,
        push_to_remote,
        create_github_pull_request,
        create_github_repo,
        set_repo_remote_url,
    )

    desc_lower = task_description.lower()
    push_wanted = any(k in desc_lower for k in [
        "push", "git push", "commit and push", "open pr", "pull request", "publish", "push this code", "push the code"
    ]) or bool(chosen_branch)

    repo_dir = str(Path(repo_path).resolve())

    # Always commit verified changes to git history
    clean_desc = task_description[:60].replace('"', '')
    commit_sha = None
    try:
        subprocess.run(["git", "add", "-A"], cwd=repo_dir, capture_output=True)
        subprocess.run(["git", "commit", "-m", f"Crewline: {clean_desc}"], cwd=repo_dir, capture_output=True)
        res_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo_dir, capture_output=True, text=True)
        if res_sha.returncode == 0 and res_sha.stdout.strip():
            commit_sha = res_sha.stdout.strip()
    except Exception as e:
        logger.warning(f"Git auto-commit failed: {e}")

    if not push_wanted:
        return {"commit_sha": commit_sha}

    safe_print(f"[bold cyan]🚀 Executing requested push command automatically...[/bold cyan]")

    # 1. Check if user asked to create a new repo: e.g. "create repo <name>" or "create a repository"
    create_match = re.search(r"create\s+(?:new\s+)?repo(?:sitory)?(?:\s+(?:name\s+)?([a-zA-Z0-9_\-\.]+))?", desc_lower)
    if create_match:
        extracted = create_match.group(1)
        if not extracted or extracted in {"named", "name", "the", "a", "an", "for"}:
            new_repo_name = os.path.basename(repo_dir) or "crewline-project"
        else:
            new_repo_name = extracted
        is_priv = "public" not in desc_lower
        repo_res = create_github_repo(name=new_repo_name, private=is_priv)
        if repo_res.get("success"):
            set_repo_remote_url(repo_dir, repo_res["clone_url"])
            safe_print(f"[bold green]✔ Created new GitHub repo {repo_res['name']} and linked origin[/bold green]")

    # 2. Check if a GitHub URL was explicitly mentioned in the task prompt
    url_match = re.search(r"(https?://github\.com/[a-zA-Z0-9_\-\.]+/[a-zA-Z0-9_\-\.]+(?:\.git)?)", task_description)
    if url_match:
        set_repo_remote_url(repo_dir, url_match.group(1))

    remote_url = get_repo_remote_url(repo_dir)
    if not remote_url:
        safe_print("[bold yellow]⚠ No remote repository configured to push to.[/bold yellow]")
        return None

    # 3. Determine target branch: user choice vs feature branch with PR vs direct to current branch / main
    from app.tools.github_tools import get_repo_current_branch
    current_branch = get_repo_current_branch(repo_dir) or "main"
    if chosen_branch and chosen_branch.strip():
        target_branch = chosen_branch.strip()
        create_pr = (target_branch.lower() not in {"main", "master"})
    elif "feature" in desc_lower or "pr" in desc_lower or "pull request" in desc_lower:
        branch_match = re.search(r"branch\s+([a-zA-Z0-9_\-\./]+)", desc_lower)
        target_branch = branch_match.group(1) if branch_match else f"crewline/patch-{uuid.uuid4().hex[:6]}"
        create_pr = True
    else:
        # Default to current active branch (or main) when user asks to push
        target_branch = current_branch
        create_pr = False

    push_res = push_to_remote(repo_dir, target_branch)
    if not push_res.get("success"):
        safe_print(f"[bold red]✖ Push failed: {push_res.get('error')}[/bold red]")
        return {"success": False, "error": push_res.get("error")}

    safe_print(f"[bold green]✔ Successfully pushed code to {remote_url} on branch '{target_branch}'[/bold green]")
    pr_url = None
    if create_pr and target_branch != "main":
        pr_res = create_github_pull_request(
            remote_url=remote_url,
            head_branch=target_branch,
            base_branch="main",
            title=f"Crewline: {clean_desc}",
            body=f"Autonomous changes for: {task_description}\n\nAll sandboxed tests and verifications passed."
        )
        if pr_res.get("success"):
            pr_url = pr_res.get("pr_url")
            safe_print(f"[bold green]✔ Opened Pull Request: {pr_url}[/bold green]")

    result_payload = {
        "success": True,
        "remote_url": remote_url,
        "branch": target_branch,
        "pr_url": pr_url,
        "commit_sha": commit_sha,
    }

    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=step_count,
            node_name="git_push",
            status="completed",
            details={
                "action": "git_push",
                "remote_url": remote_url,
                "branch": target_branch,
                "pr_url": pr_url,
                "message": f"Pushed passing code to {remote_url} on branch '{target_branch}'" + (f" and opened PR {pr_url}" if pr_url else "")
            },
            timestamp=datetime.now(timezone.utc).isoformat()
        )

    return result_payload


def run_task_pipeline(
    task_id: str,
    request: TaskRequest,
    initial_state: CrewlineState,
    start_time: str,
    entry: str = "guardrail",
) -> TaskResponse:
    """Executes the LangGraph pipeline and updates task state.

    entry="coder" re-runs from the coder with saved state (a HITL revision).
    """
    with tracker.track(task_id, initial_state.get("convex_run_id")):
        return _run_task_pipeline(task_id, request, initial_state, start_time, entry)


def _run_task_pipeline(
    task_id: str,
    request: TaskRequest,
    initial_state: CrewlineState,
    start_time: str,
    entry: str = "guardrail",
) -> TaskResponse:
    is_revision = entry != "guardrail"
    try:
        # Build & Invoke LangGraph Engine, metering every LLM call against this task
        engine = build_crewline_graph(entry)
        with track_usage(task_id, initial_state.get("usage")) as meter:
            final_state = engine.invoke(initial_state)
            final_state["usage"] = meter.to_dict()

        # Cache state for resume/approval
        STATES_DB[task_id] = final_state

        applied_patch = get_git_diff(request.repo_path_or_url) or final_state.get("current_diff") or ""
        is_wipe_task = bool(final_state.get("task_archetype") == "workspace_management")

        # Format Result & Status with strict truth-in-completion verification
        completed_time = datetime.now(timezone.utc).isoformat()
        if final_state.get("status") == "CANCELLED" or is_task_cancelled(task_id, initial_state.get("convex_run_id"), initial_state.get("session_id")):
            if CANCELLED_TASKS.reason(task_id) == "timeout":
                final_status = "FAILED"
                final_state["error_message"] = _timeout_message()
            else:
                final_status = "CANCELLED"
                final_state["error_message"] = "Execution stopped by user."
            # Rollback uncommitted files on disk
            try:
                subprocess.run(["git", "checkout", "."], cwd=str(Path(request.repo_path_or_url).resolve()), capture_output=True)
                subprocess.run(["git", "clean", "-fd"], cwd=str(Path(request.repo_path_or_url).resolve()), capture_output=True)
            except Exception:
                pass
        elif final_state.get("status") == "BLOCKED":
            final_status = "BLOCKED"
        elif final_state.get("status") == "WAITING_APPROVAL":
            final_status = "WAITING_APPROVAL"
        elif final_state.get("patch_error"):
            final_status = "FAILED"
        elif final_state.get("test_passed"):
            final_status = "SUCCESS"
        elif not final_state.get("requires_testing", True) and not final_state.get("patch_error") and final_state.get("status") not in ("FAILED", "ROLLED_BACK"):
            if applied_patch.strip() or is_wipe_task:
                final_status = "SUCCESS"
            else:
                final_status = "FAILED"
                final_state["error_message"] = "Verification failed: No files were created or modified on disk."
        elif final_state.get("status") == "SUCCESS":
            if applied_patch.strip() or is_wipe_task:
                final_status = "SUCCESS"
            else:
                final_status = "FAILED"
                final_state["error_message"] = "Verification failed: No files were created or modified on disk."
        elif final_state.get("status") == "ROLLED_BACK":
            final_status = "ROLLED_BACK"
        else:
            final_status = "FAILED"

        step_records = [
            StepRecord(
                step_number=s.get("step_number", i + 1),
                node=s.get("node", "unknown"),
                status=s.get("status", "completed"),
                details=s.get("details", {}),
                timestamp=s.get("timestamp", completed_time),
            )
            for i, s in enumerate(final_state.get("steps", []))
        ]

        response = TaskResponse(
            task_id=task_id,
            convex_run_id=initial_state.get("convex_run_id"),
            session_id=initial_state.get("session_id"),
            status=final_status,
            repo_path=request.repo_path_or_url,
            task_description=request.task_description,
            target_type=request.target_type,
            attempts=final_state.get("attempts", 0),
            max_attempts=request.max_attempts,
            applied_patch=applied_patch,
            test_output=final_state.get("test_output"),
            steps=step_records,
            approval_required=final_state.get("approval_required", False),
            approval_reason=final_state.get("approval_reason"),
            review_report=final_state.get("review_report"),
            created_at=start_time,
            completed_at=completed_time if final_status != "WAITING_APPROVAL" else None,
            error_message=final_state.get("error_message"),
            subagents=final_state.get("subagents"),
            task_streams=final_state.get("task_streams"),
            guardrail=final_state.get("guardrail"),
            require_approval=bool(final_state.get("require_approval")),
            revision_count=int(final_state.get("revision_count") or 0),
            feedback_history=list(final_state.get("feedback_history") or []),
            research=final_state.get("research"),
            usage=final_state.get("usage"),
        )

        TASKS_DB[task_id] = response

        # Record turn in persistent session database (a revision updates its turn in place)
        sess_id = initial_state.get("session_id")
        turn_no = initial_state.get("session_turn", 1)
        with _SESSION_LOCK:
            if sess_id and sess_id in SESSIONS_DB:
                history = SESSIONS_DB[sess_id]["conversation_history"]
                entry_record = {
                    "turn": turn_no,
                    "prompt": request.task_description,
                    "status": final_status,
                    "diff_summary": (applied_patch[:300] if applied_patch else "No patch"),
                }
                existing = next((h for h in history if h.get("turn") == turn_no), None) if is_revision else None
                if existing is not None:
                    existing.update(entry_record)
                else:
                    history.append(entry_record)
                    if applied_patch:
                        SESSIONS_DB[sess_id]["applied_patches"].append(applied_patch)
                SESSIONS_DB.save(sess_id)

        # Sync Final Outcome to Convex
        convex_run_id = initial_state.get("convex_run_id")
        usage = final_state.get("usage") or {}
        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status=convex_status(final_status),
                attempts=final_state.get("attempts", 0),
                applied_patch=applied_patch,
                test_output=final_state.get("test_output"),
                error_message=final_state.get("error_message"),
                total_tokens=usage.get("total_tokens") or None,
                task_streams=final_state.get("task_streams"),
                completed_at=completed_time if final_status != "WAITING_APPROVAL" else None,
            )

        # Commit changes to git and auto-push if commanded
        turn_commit_sha = None
        if final_status == "SUCCESS":
            push_res = auto_push_if_requested(
                repo_path=request.repo_path_or_url,
                task_description=request.task_description,
                convex_run_id=initial_state.get("convex_run_id"),
                step_count=len(final_state.get("steps", [])) + 1
            )
            if push_res and isinstance(push_res, dict):
                turn_commit_sha = push_res.get("commit_sha")

            if not turn_commit_sha:
                try:
                    res_sha = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(Path(request.repo_path_or_url).resolve()), capture_output=True, text=True)
                    if res_sha.returncode == 0 and res_sha.stdout.strip():
                        turn_commit_sha = res_sha.stdout.strip()
                except Exception:
                    pass

            if convex_run_id and turn_commit_sha:
                convex_service.update_run_status(
                    run_id=convex_run_id,
                    status=final_status,
                    commit_sha=turn_commit_sha,
                )

            current_turn = initial_state.get("session_turn", 1)
            with _SESSION_LOCK:
                if sess_id and sess_id in SESSIONS_DB and turn_commit_sha:
                    if "turn_commits" not in SESSIONS_DB[sess_id]:
                        SESSIONS_DB[sess_id]["turn_commits"] = {}
                    SESSIONS_DB[sess_id]["turn_commits"][current_turn] = turn_commit_sha
                    SESSIONS_DB.save(sess_id)

        _publish_report(task_id, response, final_state)

        # Terminal Output
        console.print()
        if final_status == "SUCCESS":
            console.print(f"[bold green]✔ TASK COMPLETED SUCCESSFULLY in {final_state.get('attempts')} attempt(s)![/bold green]")
        else:
            console.print(f"[bold red]✖ TASK {final_status}: {final_state.get('error_message')}[/bold red]")

        return response
    except Exception as e:
        logger.error(f"Error running task pipeline for {task_id}: {e}", exc_info=True)
        completed_time = datetime.now(timezone.utc).isoformat()
        err_msg = str(e)
        convex_run_id = initial_state.get("convex_run_id")
        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status="FAILED",
                error_message=err_msg,
                completed_at=completed_time,
            )
        failed_response = TaskResponse(
            task_id=task_id,
            convex_run_id=convex_run_id,
            status="FAILED",
            repo_path=request.repo_path_or_url,
            task_description=request.task_description,
            target_type=request.target_type,
            attempts=0,
            max_attempts=request.max_attempts,
            error_message=err_msg,
            created_at=start_time,
            completed_at=completed_time,
        )
        TASKS_DB[task_id] = failed_response
        return failed_response


def execute_task_sync(request: TaskRequest, task_id: Optional[str] = None) -> TaskResponse:
    """Synchronously executes a software engineering task through LangGraph and syncs with Convex."""
    initial_response, initial_state, start_time = init_task_run(request, task_id)
    if initial_response.status == "FAILED":
        return initial_response
    return run_task_pipeline(initial_response.task_id, request, initial_state, start_time)


def execute_task_async(
    request: TaskRequest,
    background_tasks: Optional[BackgroundTasks] = None,
    task_id: Optional[str] = None,
) -> TaskResponse:
    """Queues a task for the worker pool and returns its PENDING TaskResponse immediately.

    `background_tasks` is accepted for API compatibility but no longer used:
    the durable job queue replaces in-process background tasks.
    """
    initial_response, initial_state, start_time = init_task_run(request, task_id, queued=True)
    if initial_response.status == "FAILED":
        return initial_response

    _enqueue_job(
        "run_task",
        initial_response,
        {
            "request": request.model_dump(),
            "initial_state": initial_state,
            "start_time": start_time,
        },
    )
    return initial_response


def _enqueue_job(kind: str, task: TaskResponse, payload: Dict[str, Any]) -> str:
    """Persist a job and wake the worker pool (starting it if workers are embedded)."""
    from app.orchestrator.worker import get_worker_pool

    job_id = get_store().enqueue_job(
        kind=kind,
        task_id=task.task_id,
        payload=payload,
        repo_path=task.repo_path,
        convex_run_id=task.convex_run_id,
        session_id=task.session_id,
        max_retries=settings.JOB_MAX_RETRIES,
    )
    if task.convex_run_id:
        convex_service.record_heartbeats([task.convex_run_id], tracker.worker_id)

    pool = get_worker_pool()
    if settings.EMBEDDED_WORKERS:
        pool.start()
    elif not pool.running:
        logger.info(f"Queued {task.task_id}; waiting for a worker process (python -m app.worker).")
    pool.notify()
    return job_id


def _run_resume_approval_pipeline(
    task_id: str,
    repo_path: str,
    diff_patch: str,
    convex_run_id: Optional[str],
    task_desc: str,
    chosen_branch: Optional[str] = None,
) -> TaskResponse:
    """Helper to apply approved diff, run sandbox tests, and commit."""
    state = STATES_DB.get(task_id, {})
    with tracker.track(task_id, convex_run_id), track_usage(task_id, state.get("usage")) as meter:
        task_resp = _apply_approved_changes(
            task_id, repo_path, diff_patch, convex_run_id, task_desc, chosen_branch
        )
        task_resp.usage = meter.to_dict()
    TASKS_DB.save(task_id)
    _publish_report(task_id, task_resp, state)
    return task_resp


def _apply_approved_changes(
    task_id: str,
    repo_path: str,
    diff_patch: str,
    convex_run_id: Optional[str],
    task_desc: str,
    chosen_branch: Optional[str] = None,
) -> TaskResponse:
    task_resp = TASKS_DB[task_id]
    state = STATES_DB.get(task_id, {})
    completed_time = datetime.now(timezone.utc).isoformat()
    repo_path = str(resolve_repo_path(repo_path))

    logger.info(f"Task {task_id} approved by user. Executing staged synchronization pipeline on {repo_path}...")
    apply_success = True
    apply_err = None

    # Step 1: Execute approved workspace wipe or folder deletion FIRST
    if is_delete_all_request(task_desc):
        logger.info(f"Task {task_id} Step 1/4: Wiping repository contents on approved clean slate...")
        wipe_ok, wipe_err = wipe_repo_contents(repo_path)
        if not wipe_ok:
            apply_success = False
            apply_err = f"Workspace wipe failed: {wipe_err}"
    elif is_delete_folder_request(task_desc):
        logger.info(f"Task {task_id} Step 1/4: Deleting requested target folder...")
        del_ok, del_err = delete_folder_by_task(repo_path, task_desc)
        if not del_ok:
            apply_success = False
            apply_err = f"Folder deletion failed: {del_err}"

    # Step 2: Write all staged files and artifacts generated by subagents onto clean workspace
    staged_artifacts = state.get("subagent_artifacts", {})
    staged_files = staged_artifacts.get("files", {})
    if apply_success and staged_files:
        logger.info(f"Task {task_id} Step 2/4: Applying {len(staged_files)} staged subagent files onto clean workspace...")
        for rel_name, content in staged_files.items():
            try:
                dest = Path(repo_path) / rel_name
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(content, encoding="utf-8")
                logger.info(f"Wrote staged file: {dest}")
            except Exception as fe:
                logger.warning(f"Could not write staged file {rel_name}: {fe}")

    # Also check written_file from writer specialist
    if apply_success and staged_artifacts.get("written_file"):
        w_fname = staged_artifacts.get("written_file")
        w_text = staged_artifacts.get("written_text")
        if w_text and w_fname:
            try:
                dest = Path(repo_path) / w_fname
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_text(w_text, encoding="utf-8")
                logger.info(f"Wrote staged written_file: {dest}")
            except Exception as we:
                logger.warning(f"Could not write {w_fname}: {we}")

    # Step 3: If task includes project scaffolding (or was staged pending wipe), scaffold onto clean workspace
    from app.tools.project_scaffolder import wants_new_project_scaffold
    staged = state.get("subagent_artifacts", {}) or {}
    # Only a scaffold that was explicitly requested and still staged is applied here
    # (one that already ran during the pipeline must not be written twice).
    is_scaffold_task = bool(staged.get("pending_scaffold")) or (
        wants_new_project_scaffold(task_desc) and not (staged.get("scaffold") or {}).get("created_files")
    )

    if apply_success and is_scaffold_task:
        from app.tools.project_scaffolder import scaffold_project
        logger.info(f"Task {task_id} Step 3/4: Applying project scaffold onto clean workspace...")
        scaff_ok, scaff_msg, created_files = scaffold_project(repo_path, task_desc)
        if not scaff_ok and not created_files:
            logger.warning(f"Scaffolding notice: {scaff_msg}")

    # Step 4: Apply synthesized code diff patches from subagents (e.g. backend routes, content files, components)
    if apply_success and diff_patch and "diff --git" in diff_patch:
        # Filter out the dummy ALL_FILES_AND_FOLDERS delete diff if present
        raw_sections = diff_patch.split("diff --git ")
        filtered_sections = [
            s for s in raw_sections 
            if s.strip() and not s.startswith("a/ALL_FILES_AND_FOLDERS") and not s.startswith("a/folder")
        ]
        if filtered_sections:
            clean_diff = "diff --git " + "diff --git ".join(filtered_sections)
            logger.info(f"Task {task_id} Step 4/4: Applying synthesized subagent diff patches...")
            patch_ok, patch_err = apply_unified_diff(repo_path, clean_diff)
            if not patch_ok:
                logger.warning(f"Diff apply notice: {patch_err}")

    # Step 5: Synthesis Safety Net for Composite Wipe-and-Create Tasks
    if apply_success and is_composite_wipe_and_create(task_desc):
        existing_items = [p for p in Path(repo_path).iterdir() if p.name != ".git"]
        if not existing_items:
            logger.info(f"Task {task_id} Safety Net: Synthesizing requested features directly onto clean workspace...")
            from app.agents.subagent_dispatcher import _execute_frontend_specialist
            dummy_sa = {
                "id": "agent_wonders_ui",
                "name": "Frontend UI Specialist",
                "role": "frontend_specialist",
                "goal": task_desc,
                "status": "pending",
            }
            _execute_frontend_specialist(dummy_sa, state, state.get("subagent_artifacts", {}))

    if not apply_success:
        final_status = "FAILED"
        err_msg = f"Approved actions failed to apply: {apply_err}"
        task_resp.status = final_status
        task_resp.error_message = err_msg
        task_resp.completed_at = completed_time

        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status=final_status,
                error_message=err_msg,
                completed_at=completed_time,
            )
            convex_service.resolve_approval(run_id=convex_run_id, status="REJECTED")
        return task_resp

    # Run tests using Docker sandbox or fallback if required
    is_pure_wipe = (
        (is_delete_all_request(task_desc) or is_delete_folder_request(task_desc))
        and not is_composite_wipe_and_create(task_desc)
        and not is_scaffold_task
    )
    requires_testing = state.get("requires_testing", True) and not is_pure_wipe

    if requires_testing:
        from app.tools.docker_sandbox import run_sandboxed_tests
        test_passed, test_out, mode = run_sandboxed_tests(repo_path)
    else:
        test_passed = True
        test_out = "Automated tests skipped: Task archetype does not require test verification."

    if CANCELLED_TASKS.reason(task_id) == "timeout":
        final_status = "FAILED"
        err_msg = _timeout_message()
    elif test_passed:
        final_status = "SUCCESS"
        err_msg = None
        # Commit changes to git and auto-push if commanded
        auto_push_if_requested(
            repo_path=repo_path,
            task_description=task_desc,
            convex_run_id=convex_run_id,
            step_count=len(task_resp.steps) + 1,
            chosen_branch=chosen_branch,
        )
    else:
        final_status = "FAILED"
        err_msg = "Tests failed after patch application."

    task_resp.status = final_status
    task_resp.test_output = test_out
    task_resp.error_message = err_msg
    task_resp.applied_patch = get_git_diff(repo_path) or diff_patch
    task_resp.completed_at = completed_time

    if convex_run_id:
        convex_service.update_run_status(
            run_id=convex_run_id,
            status=final_status,
            applied_patch=task_resp.applied_patch,
            test_output=test_out,
            error_message=err_msg,
            completed_at=completed_time,
        )
        convex_service.resolve_approval(run_id=convex_run_id, status="APPROVED" if test_passed else "REJECTED")

    return task_resp


def resume_task_after_approval(
    task_id: str,
    approved: bool,
    background_tasks: Optional[BackgroundTasks] = None,
    chosen_branch: Optional[str] = None,
) -> TaskResponse:
    """Resumes execution after a human approves or rejects a high-risk change."""
    task_id = _resolve_task_id(task_id)
    task_resp = TASKS_DB[task_id]
    state = STATES_DB.get(task_id, {})
    repo_path = task_resp.repo_path
    diff_patch = task_resp.applied_patch or state.get("current_diff", "")
    convex_run_id = task_resp.convex_run_id
    completed_time = datetime.now(timezone.utc).isoformat()

    if not approved:
        # Rejection: Discard patch & Rollback
        logger.info(f"Task {task_id} rejected by user. Rolling back...")
        rollback_repo(repo_path, state.get("initial_commit"))
        final_status = "ROLLED_BACK"
        err_msg = "Task rejected by human reviewer. Changes were rolled back."

        task_resp.status = final_status
        task_resp.error_message = err_msg
        task_resp.completed_at = completed_time
        TASKS_DB.save(task_id)

        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status=final_status,
                error_message=err_msg,
                completed_at=completed_time,
            )
            convex_service.resolve_approval(run_id=convex_run_id, status="REJECTED")

        _publish_report(task_id, task_resp, state)
        return task_resp

    # If approved and background execution is requested: queue it for a worker.
    if background_tasks is not None:
        task_resp.status = "PENDING"
        TASKS_DB.save(task_id)
        if convex_run_id:
            convex_service.update_run_status(run_id=convex_run_id, status="PENDING")
            convex_service.resolve_approval(run_id=convex_run_id, status="APPROVED")
        _enqueue_job(
            "resume_approval",
            task_resp,
            {
                "repo_path": repo_path,
                "diff_patch": diff_patch,
                "convex_run_id": convex_run_id,
                "task_desc": task_resp.task_description,
                "chosen_branch": chosen_branch,
            },
        )
        return task_resp

    return _run_resume_approval_pipeline(
        task_id,
        repo_path,
        diff_patch,
        convex_run_id,
        task_resp.task_description,
        chosen_branch,
    )


def request_task_revision(task_id: str, feedback: str) -> TaskResponse:
    """Human-in-the-loop "request changes": discard the proposed patch and rerun the
    coder with the reviewer's feedback. The revised change pauses for review again."""
    task_id = _resolve_task_id(task_id)
    task_resp = TASKS_DB[task_id]
    if task_resp.status != "WAITING_APPROVAL":
        raise RuntimeError(f"Only a task waiting for review can be revised (this one is {task_resp.status}).")
    state = STATES_DB.get(task_id)
    if not state:
        raise RuntimeError("The agent state for this task was not found, so it can't be revised. Reject it and start a new turn.")

    feedback = (feedback or "").strip()
    revision = int(state.get("revision_count") or 0) + 1
    if revision > settings.MAX_REVISIONS:
        raise RuntimeError(f"This task already had {settings.MAX_REVISIONS} revision(s). Approve or reject the change.")

    now_iso = datetime.now(timezone.utc).isoformat()
    history = list(state.get("feedback_history") or []) + [{"round": revision, "feedback": feedback, "at": now_iso}]

    # The coder starts again from the baseline commit, not on top of the rejected patch.
    rollback_repo(task_resp.repo_path, state.get("initial_commit"))
    state.update({
        "human_feedback": feedback,
        "feedback_history": history,
        "revision_count": revision,
        "require_approval": True,   # the reviewer sees the revised change before it is applied
        "status": "RUNNING",
        "attempts": 0,
        "current_diff": "",
        "patch_error": None,
        "test_passed": False,
        "test_output": "",
        "history": [],
        "approval_required": False,
        "approval_reason": None,
        "error_message": None,
    })
    STATES_DB[task_id] = state

    task_resp.status = "PENDING"
    task_resp.revision_count = revision
    task_resp.feedback_history = history
    task_resp.approval_required = False
    task_resp.approval_reason = None
    task_resp.error_message = None
    task_resp.completed_at = None
    TASKS_DB.save(task_id)

    convex_run_id = task_resp.convex_run_id
    if convex_run_id:
        convex_service.resolve_approval(run_id=convex_run_id, status="REJECTED")
        convex_service.update_run_status(run_id=convex_run_id, status="PENDING", error_message="")
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=len(state.get("steps") or []) + 1,
            node_name="human_feedback",
            status="completed",
            details={
                "round": revision,
                "feedback": feedback,
                "message": f"Reviewer requested changes (round {revision} of {settings.MAX_REVISIONS}).",
            },
            timestamp=now_iso,
        )

    _enqueue_job("revise_task", task_resp, {"start_time": task_resp.created_at})
    logger.info(f"Task {task_id}: revision {revision} queued with reviewer feedback.")
    return task_resp


def revert_workspace_to_turn(
    repo_path: str,
    session_id: str,
    target_turn: int,
    target_commit_sha: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Rolls back the local repository to the exact git commit of target_turn,
    cleans all uncommitted/subsequent files on disk, prunes conversation memory in SESSIONS_DB,
    and calls Convex to prune newer runs/steps.
    """
    repo_dir = str(Path(repo_path).resolve())
    safe_print(f"[bold yellow]↺ Reverting local workspace {repo_dir} to Turn {target_turn}...[/bold yellow]")

    # 1. Resolve commit SHA if not directly passed
    if not target_commit_sha and session_id in SESSIONS_DB:
        sess = SESSIONS_DB[session_id]
        if "turn_commits" in sess:
            target_commit_sha = sess["turn_commits"].get(target_turn)

    # 2. Perform physical git rollback on local filesystem
    git_reset_ok = False
    git_msg = ""
    try:
        if target_commit_sha:
            res1 = subprocess.run(["git", "reset", "--hard", target_commit_sha], cwd=repo_dir, capture_output=True, text=True)
            res2 = subprocess.run(["git", "clean", "-fd"], cwd=repo_dir, capture_output=True, text=True)
            if res1.returncode == 0:
                git_reset_ok = True
                git_msg = f"Reset local repository to snapshot {target_commit_sha[:8]} and removed newer files."
                safe_print(f"[bold green]✔ {git_msg}[/bold green]")
            else:
                git_msg = f"git reset failed: {res1.stderr}"
                safe_print(f"[bold red]✖ {git_msg}[/bold red]")
        else:
            # Fallback: find commit in git log corresponding to target turn
            try:
                log_proc = subprocess.run(
                    ["git", "log", "--grep=Crewline:", "--oneline", "-n", "20"],
                    cwd=repo_dir,
                    capture_output=True,
                    text=True,
                )
                lines = [l.strip() for l in log_proc.stdout.splitlines() if l.strip()]
                if lines:
                    chosen_sha = lines[-1].split()[0]
                    res1 = subprocess.run(["git", "reset", "--hard", chosen_sha], cwd=repo_dir, capture_output=True, text=True)
                    subprocess.run(["git", "clean", "-fd"], cwd=repo_dir, capture_output=True, text=True)
                    git_reset_ok = (res1.returncode == 0)
                    git_msg = f"Reset repository to commit {chosen_sha}."
                    target_commit_sha = chosen_sha
                else:
                    subprocess.run(["git", "reset", "--hard", "HEAD"], cwd=repo_dir, capture_output=True, text=True)
                    subprocess.run(["git", "clean", "-fd"], cwd=repo_dir, capture_output=True, text=True)
                    git_reset_ok = True
                    git_msg = "Reset workspace to clean working tree."
            except Exception as e_log:
                git_msg = f"Fallback git reset error: {e_log}"
    except Exception as e:
        git_msg = f"Failed to reset local files: {str(e)}"
        logger.error(git_msg)

    # 3. Prune the persisted session memory
    with _SESSION_LOCK:
        if session_id in SESSIONS_DB:
            sess = SESSIONS_DB[session_id]
            sess["turn"] = target_turn
            sess["conversation_history"] = [
                h for h in sess.get("conversation_history", []) if h.get("turn", 0) <= target_turn
            ]
            if "turn_commits" in sess:
                sess["turn_commits"] = {
                    t: c for t, c in sess["turn_commits"].items() if t <= target_turn
                }
            SESSIONS_DB.save(session_id)

    # 4. Prune Convex runs and steps
    convex_res = convex_service.revert_session_to_turn(session_id, target_turn)

    return {
        "success": git_reset_ok,
        "session_id": session_id,
        "target_turn": target_turn,
        "commit_sha": target_commit_sha,
        "git_message": git_msg,
        "convex_result": convex_res,
    }


# ---------------------------------------------------------------------------
# Worker job handlers and watchdog hooks
# ---------------------------------------------------------------------------
from app.orchestrator.worker import register_handler  # noqa: E402  (worker imports runner lazily)


def _timeout_message() -> str:
    minutes = max(1, round(settings.TASK_TIMEOUT_SECONDS / 60))
    return f"Timed out: the task ran longer than {minutes} minutes and was stopped."


def _clean_working_tree(repo_path: Optional[str]) -> None:
    """Discard uncommitted changes, as a user stop does."""
    if not repo_path or not Path(repo_path).exists():
        return
    try:
        target = str(Path(repo_path).resolve())
        status = subprocess.run(["git", "status", "--porcelain"], cwd=target, capture_output=True, text=True)
        if status.stdout.strip():
            subprocess.run(["git", "checkout", "."], cwd=target, capture_output=True)
            subprocess.run(["git", "clean", "-fd"], cwd=target, capture_output=True)
    except Exception as e:
        logger.warning(f"Could not clean working tree at {repo_path}: {e}")


def fail_task(task_id: str, message: str, clean_repo: bool = False) -> None:
    """Mark a task FAILED locally and in Convex (used by workers and the watchdog)."""
    now_iso = datetime.now(timezone.utc).isoformat()
    task = TASKS_DB.get(task_id)
    if task is not None and task.status not in TERMINAL_TASK_STATUSES:
        task.status = "FAILED"
        task.error_message = message
        task.completed_at = now_iso
        TASKS_DB.save(task_id)
    convex_run_id = task.convex_run_id if task else None
    if convex_run_id:
        convex_service.update_run_status(
            run_id=convex_run_id,
            status="FAILED",
            error_message=message,
            completed_at=now_iso,
        )
    if clean_repo and task is not None:
        _clean_working_tree(task.repo_path)


def mark_task_requeued(task_id: str, attempt: int) -> None:
    """A dead worker's job went back to the queue: show the task as PENDING again."""
    task = TASKS_DB.get(task_id)
    if task is None:
        return
    task.status = "PENDING"
    task.error_message = None
    TASKS_DB.save(task_id)
    if task.convex_run_id:
        convex_service.update_run_status(run_id=task.convex_run_id, status="PENDING")
        convex_service.add_step(
            run_id=task.convex_run_id,
            step_number=len(task.steps) + 1,
            node_name="worker_recovery",
            status="completed",
            details={
                "action": "requeue",
                "message": f"The worker running attempt {attempt} stopped responding. "
                           "The task was re-queued and will restart from a clean checkout.",
            },
            timestamp=datetime.now(timezone.utc).isoformat(),
        )


def handle_task_timeout(task_id: str) -> None:
    """Fail a hung task now and ask it to stop at its next cancellation check."""
    CANCELLED_TASKS.add(task_id, reason="timeout")
    fail_task(task_id, _timeout_message(), clean_repo=False)


def _mark_job_started(task_id: str) -> Optional[TaskResponse]:
    task = TASKS_DB.get(task_id)
    if task is None:
        return None
    task.status = "RUNNING"
    TASKS_DB.save(task_id)
    if task.convex_run_id:
        convex_service.update_run_status(run_id=task.convex_run_id, status="RUNNING")
    return task


def _prepare_retry(job: Dict[str, Any], initial_commit: Optional[str], repo_path: str) -> None:
    """A retried job starts from the task's baseline commit, not a half-edited tree."""
    if job.get("attempts", 1) > 1 and initial_commit:
        ok, msg = rollback_repo(repo_path, initial_commit)
        logger.info(f"Retry of {job['task_id']}: reset {repo_path} to {initial_commit[:8]} ({msg if not ok else 'ok'}).")


@register_handler("run_task")
def _job_run_task(job: Dict[str, Any], payload: Dict[str, Any]) -> None:
    task_id = job["task_id"]
    request = TaskRequest(**payload["request"])
    initial_state: CrewlineState = payload["initial_state"]
    if is_task_cancelled(task_id, initial_state.get("convex_run_id")):
        logger.info(f"Skipping {task_id}: it was stopped before a worker picked it up.")
        return
    _prepare_retry(job, initial_state.get("initial_commit"), request.repo_path_or_url)
    _mark_job_started(task_id)
    run_task_pipeline(task_id, request, initial_state, payload["start_time"])


@register_handler("resume_approval")
def _job_resume_approval(job: Dict[str, Any], payload: Dict[str, Any]) -> None:
    task_id = job["task_id"]
    if is_task_cancelled(task_id, payload.get("convex_run_id")):
        logger.info(f"Skipping approval resume for {task_id}: it was stopped.")
        return
    state = STATES_DB.get(task_id, {})
    _prepare_retry(job, state.get("initial_commit"), payload["repo_path"])
    _mark_job_started(task_id)
    _run_resume_approval_pipeline(
        task_id,
        payload["repo_path"],
        payload["diff_patch"],
        payload.get("convex_run_id"),
        payload["task_desc"],
        payload.get("chosen_branch"),
    )


@register_handler("revise_task")
def _job_revise_task(job: Dict[str, Any], payload: Dict[str, Any]) -> None:
    """Rerun the coder (and the review/test steps after it) with reviewer feedback."""
    task_id = job["task_id"]
    task = TASKS_DB.get(task_id)
    state = STATES_DB.get(task_id)
    if task is None or not state:
        logger.warning(f"Revision job for {task_id} has no saved task/state; skipping.")
        return
    if is_task_cancelled(task_id, task.convex_run_id):
        logger.info(f"Skipping revision for {task_id}: it was stopped.")
        return
    _prepare_retry(job, state.get("initial_commit"), task.repo_path)
    _mark_job_started(task_id)
    request = TaskRequest(
        repo_path_or_url=task.repo_path,
        task_description=task.task_description,
        target_type=task.target_type,
        max_attempts=task.max_attempts,
        model_name=state.get("model_name"),
        session_id=task.session_id,
        require_approval=True,
    )
    run_task_pipeline(task_id, request, state, payload.get("start_time") or task.created_at, entry="coder")
