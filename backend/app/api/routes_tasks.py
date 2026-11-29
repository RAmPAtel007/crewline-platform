import logging
from typing import List, Optional
from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import PlainTextResponse

from app.schemas.task import TaskRequest, TaskResponse, StopTaskRequest, ReviseRequest
from app.orchestrator.runner import (
    execute_task_sync,
    execute_task_async,
    resume_task_after_approval,
    request_task_revision,
    stop_task_execution,
    TASKS_DB,
    STATES_DB,
    _resolve_task_id,
)
from app.orchestrator.report import build_run_report
from app.tools.input_guardrails import evaluate_input
from app.db.convex_client import convex_service

logger = logging.getLogger("crewline.api.tasks")
router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.post("", response_model=TaskResponse)
def create_task(
    request: TaskRequest,
    background_tasks: BackgroundTasks,
    sync: bool = False,
):
    """
    Trigger an autonomous software engineering task run.
    Executes the LangGraph Coder -> Tester loop and syncs real-time with Convex.
    Runs asynchronously in the background by default unless sync=True or request.background=False.
    """
    try:
        if sync or not request.background:
            response = execute_task_sync(request)
        else:
            response = execute_task_async(request, background_tasks)
        return response
    except Exception as e:
        logger.error(f"Error executing task: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


from pydantic import BaseModel

class ApproveRequest(BaseModel):
    branch_name: Optional[str] = None


class RevertTaskRequest(BaseModel):
    session_id: str
    repo_path: str
    target_turn: int
    target_commit_sha: Optional[str] = None


@router.post("/stop")
def stop_running_task(payload: Optional[StopTaskRequest] = None):
    """
    Halts execution of an active task, marks status as CANCELLED, and rolls back any uncommitted changes.
    Can be stopped by task_id, convex_run_id, or session_id.
    """
    try:
        t_id = payload.task_id if payload else None
        c_id = payload.convex_run_id if payload else None
        s_id = payload.session_id if payload else None
        r_path = payload.repo_path if payload else None
        res = stop_task_execution(
            task_id=t_id,
            convex_run_id=c_id,
            session_id=s_id,
            repo_path=r_path,
        )
        return res
    except Exception as e:
        logger.error(f"Error stopping task: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/stop")
def stop_specific_task(task_id: str, payload: Optional[StopTaskRequest] = None):
    """Halts execution of a specific task by task_id."""
    try:
        r_path = payload.repo_path if payload else None
        c_id = payload.convex_run_id if payload else None
        res = stop_task_execution(
            task_id=task_id,
            convex_run_id=c_id,
            repo_path=r_path,
        )
        return res
    except Exception as e:
        logger.error(f"Error stopping task {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/revert")
def revert_to_turn(request: RevertTaskRequest):
    """
    Rolls back local repository files and git history to the exact snapshot of target_turn,
    cleans all newer files on disk, prunes session memory, and prunes Convex records.
    """
    try:
        from app.orchestrator.runner import revert_workspace_to_turn
        result = revert_workspace_to_turn(
            repo_path=request.repo_path,
            session_id=request.session_id,
            target_turn=request.target_turn,
            target_commit_sha=request.target_commit_sha,
        )
        return result
    except Exception as e:
        logger.error(f"Error reverting session {request.session_id} to turn {request.target_turn}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/approve", response_model=TaskResponse)
def approve_task(
    task_id: str,
    background_tasks: BackgroundTasks,
    payload: Optional[ApproveRequest] = None,
    sync: bool = False,
):
    """Approve a paused high-risk task and resume execution to apply, test, and push."""
    try:
        chosen_branch = payload.branch_name if payload else None
        response = resume_task_after_approval(
            task_id,
            approved=True,
            background_tasks=None if sync else background_tasks,
            chosen_branch=chosen_branch,
        )
        return response
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error approving task {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/reject", response_model=TaskResponse)
def reject_task(task_id: str):
    """Reject a high-risk task and roll back repository changes."""
    try:
        response = resume_task_after_approval(task_id, approved=False)
        return response
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"Error rejecting task {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/{task_id}/revise", response_model=TaskResponse)
def revise_task(task_id: str, payload: ReviseRequest):
    """Request changes on a task waiting for review: the coder redoes the work using the
    feedback, then the revised change pauses for review again."""
    try:
        return request_task_revision(task_id, payload.feedback)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except RuntimeError as e:
        raise HTTPException(status_code=409, detail=str(e))
    except Exception as e:
        logger.error(f"Error revising task {task_id}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{task_id}/report", response_class=PlainTextResponse)
def get_task_report(task_id: str):
    """Markdown report of the run: guardrail, plan, research, changes, review, tests, usage."""
    try:
        resolved = _resolve_task_id(task_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    task = TASKS_DB[resolved]
    report = task.report or build_run_report(task, STATES_DB.get(resolved, {}))
    return PlainTextResponse(report, media_type="text/markdown; charset=utf-8")


class GuardrailCheckRequest(BaseModel):
    task_description: str


@router.post("/guardrail/check")
def check_guardrail(payload: GuardrailCheckRequest):
    """Dry-run the input guardrail on a prompt without starting a task."""
    result = evaluate_input(payload.task_description)
    return result.to_dict()


@router.get("", response_model=List[TaskResponse])
def list_tasks():
    """List all registered and completed task runs."""
    return list(TASKS_DB.values())


@router.get("/{task_id}", response_model=TaskResponse)
def get_task(task_id: str):
    """Retrieve execution details, steps, and status for a specific task."""
    if task_id not in TASKS_DB:
        raise HTTPException(status_code=404, detail=f"Task '{task_id}' not found.")
    return TASKS_DB[task_id]


@router.get("/session/{session_id}")
def get_session_info(session_id: str):
    """Retrieve history and context for a continuous workspace session."""
    from app.orchestrator.runner import SESSIONS_DB
    if session_id not in SESSIONS_DB:
        raise HTTPException(status_code=404, detail="Session not found")
    return SESSIONS_DB[session_id]
