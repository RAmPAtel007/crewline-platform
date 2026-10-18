import sys
import uuid
import logging
from datetime import datetime, timezone
from typing import Dict, Optional
from rich.console import Console

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

from fastapi import BackgroundTasks
from app.orchestrator.state import CrewlineState
from app.orchestrator.graph import build_crewline_graph
from app.schemas.task import TaskRequest, TaskResponse, StepRecord
from app.tools.git_tools import ensure_git_repo, get_git_diff, rollback_repo, apply_unified_diff
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.runner")
console = Console(force_terminal=True)

# In-memory registry of active/recent runs
TASKS_DB: Dict[str, TaskResponse] = {}
STATES_DB: Dict[str, CrewlineState] = {}


def init_task_run(request: TaskRequest, task_id: Optional[str] = None) -> tuple[TaskResponse, CrewlineState, str]:
    """Initializes task records, Convex run tracking, and validates the git repo."""
    task_id = task_id or f"task-{uuid.uuid4().hex[:8]}"
    start_time = datetime.now(timezone.utc).isoformat()

    console.rule(f"[bold cyan]🚀 Starting Crewline Task: {task_id}[/bold cyan]")
    console.print(f"[bold]Target Repository:[/bold] {request.repo_path_or_url}")
    console.print(f"[bold]Task Prompt:[/bold] {request.task_description}")
    console.print(f"[bold]Target Type:[/bold] {request.target_type}")
    console.print(f"[bold]Max Attempts:[/bold] {request.max_attempts}")

    # 1. Initialize Run in Convex Database
    convex_run_id = convex_service.create_run(
        task_description=request.task_description,
        repo_url=request.repo_path_or_url,
        target_type=request.target_type,
        max_attempts=request.max_attempts,
        model_name=request.model_name or settings.CODER_MODEL,
    )

    if convex_run_id:
        console.print(f"[bold green]✔ Synced with Convex Cloud Run ID:[/bold green] {convex_run_id}")

    # 2. Initialize Git baseline
    try:
        initial_commit = ensure_git_repo(request.repo_path_or_url)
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

    # 3. Update Convex status to RUNNING
    if convex_run_id:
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
    }

    initial_response = TaskResponse(
        task_id=task_id,
        convex_run_id=convex_run_id,
        status="RUNNING",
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
    )

    TASKS_DB[task_id] = initial_response
    STATES_DB[task_id] = initial_state
    return initial_response, initial_state, start_time


def run_task_pipeline(
    task_id: str,
    request: TaskRequest,
    initial_state: CrewlineState,
    start_time: str,
) -> TaskResponse:
    """Executes the LangGraph Coder -> Tester loop and updates task state."""
    try:
        # Build & Invoke LangGraph Engine
        engine = build_crewline_graph()
        final_state = engine.invoke(initial_state)

        # Cache state for resume/approval
        STATES_DB[task_id] = final_state

        # Format Result & Status
        completed_time = datetime.now(timezone.utc).isoformat()
        if final_state.get("status") == "WAITING_APPROVAL":
            final_status = "WAITING_APPROVAL"
        elif final_state.get("test_passed"):
            final_status = "SUCCESS"
        elif final_state.get("status") == "ROLLED_BACK":
            final_status = "ROLLED_BACK"
        else:
            final_status = "FAILED"

        applied_patch = get_git_diff(request.repo_path_or_url) if final_status == "SUCCESS" else final_state.get("current_diff")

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
        )

        TASKS_DB[task_id] = response

        # Sync Final Outcome to Convex
        convex_run_id = initial_state.get("convex_run_id")
        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status=final_status,
                attempts=final_state.get("attempts", 0),
                applied_patch=applied_patch,
                test_output=final_state.get("test_output"),
                error_message=final_state.get("error_message"),
                completed_at=completed_time if final_status != "WAITING_APPROVAL" else None,
            )

        # Commit changes to git history on SUCCESS
        if final_status == "SUCCESS":
            try:
                import subprocess
                from pathlib import Path
                repo_dir = str(Path(request.repo_path_or_url).resolve())
                subprocess.run(["git", "add", "-A"], cwd=repo_dir, capture_output=True)
                clean_desc = request.task_description[:50].replace('"', '')
                subprocess.run(["git", "commit", "-m", f"Crewline: {clean_desc}"], cwd=repo_dir, capture_output=True)
            except Exception as e:
                logger.warning(f"Auto-commit on task success failed: {e}")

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
    background_tasks: BackgroundTasks,
    task_id: Optional[str] = None,
) -> TaskResponse:
    """Asynchronously starts a task run in the background and returns initial TaskResponse immediately."""
    initial_response, initial_state, start_time = init_task_run(request, task_id)
    if initial_response.status == "FAILED":
        return initial_response

    background_tasks.add_task(
        run_task_pipeline,
        initial_response.task_id,
        request,
        initial_state,
        start_time,
    )
    return initial_response


def _run_resume_approval_pipeline(
    task_id: str,
    repo_path: str,
    diff_patch: str,
    convex_run_id: Optional[str],
    task_desc: str,
) -> TaskResponse:
    """Helper to apply approved diff, run sandbox tests, and commit."""
    task_resp = TASKS_DB[task_id]
    completed_time = datetime.now(timezone.utc).isoformat()

    logger.info(f"Task {task_id} approved by user. Applying patch and running tests...")
    apply_success, apply_err = apply_unified_diff(repo_path, diff_patch)

    if not apply_success:
        final_status = "FAILED"
        err_msg = f"Approved patch failed to apply: {apply_err}"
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

    # Run tests using Docker sandbox or fallback
    from app.tools.docker_sandbox import run_sandboxed_tests
    test_passed, test_out, mode = run_sandboxed_tests(repo_path)

    if test_passed:
        final_status = "SUCCESS"
        err_msg = None
        # Auto-commit to git
        try:
            import subprocess
            from pathlib import Path
            repo_dir = str(Path(repo_path).resolve())
            subprocess.run(["git", "add", "-A"], cwd=repo_dir, capture_output=True)
            clean_desc = task_desc[:50].replace('"', '')
            subprocess.run(["git", "commit", "-m", f"Crewline (Approved): {clean_desc}"], cwd=repo_dir, capture_output=True)
        except Exception as e:
            logger.warning(f"Auto-commit on approval success failed: {e}")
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
) -> TaskResponse:
    """Resumes execution after a human approves or rejects a high-risk change."""
    # Lookup by task_id or convex_run_id
    resolved_id = task_id
    if resolved_id not in TASKS_DB:
        for tid, t in TASKS_DB.items():
            if t.convex_run_id == task_id:
                resolved_id = tid
                break
    if resolved_id not in TASKS_DB:
        raise ValueError(f"Task '{task_id}' not found in active tasks.")

    task_id = resolved_id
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

        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status=final_status,
                error_message=err_msg,
                completed_at=completed_time,
            )
            convex_service.resolve_approval(run_id=convex_run_id, status="REJECTED")

        return task_resp

    # If approved and background execution is available:
    if background_tasks is not None:
        task_resp.status = "RUNNING"
        if convex_run_id:
            convex_service.update_run_status(run_id=convex_run_id, status="RUNNING")
            convex_service.resolve_approval(run_id=convex_run_id, status="APPROVED")
        background_tasks.add_task(
            _run_resume_approval_pipeline,
            task_id,
            repo_path,
            diff_patch,
            convex_run_id,
            task_resp.task_description,
        )
        return task_resp

    return _run_resume_approval_pipeline(
        task_id,
        repo_path,
        diff_patch,
        convex_run_id,
        task_resp.task_description,
    )
