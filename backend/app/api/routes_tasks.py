import logging
from typing import List
from fastapi import APIRouter, HTTPException, BackgroundTasks

from app.schemas.task import TaskRequest, TaskResponse
from app.orchestrator.runner import execute_task_sync, TASKS_DB
from app.db.convex_client import convex_service

logger = logging.getLogger("crewline.api.tasks")
router = APIRouter(prefix="/api/tasks", tags=["Tasks"])


@router.post("", response_model=TaskResponse)
def create_task(request: TaskRequest):
    """
    Trigger an autonomous software engineering task run.
    Executes the LangGraph Coder -> Tester loop and syncs real-time with Convex.
    """
    try:
        response = execute_task_sync(request)
        return response
    except Exception as e:
        logger.error(f"Error executing task: {e}")
        raise HTTPException(status_code=500, detail=str(e))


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
