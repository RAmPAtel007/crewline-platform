import pytest
import tempfile
import shutil
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.orchestrator.runner import (
    stop_task_execution,
    is_task_cancelled,
    TASKS_DB,
    CANCELLED_TASKS,
)
from app.schemas.task import TaskResponse
from app.tools.git_tools import ensure_git_repo

client = TestClient(app)


def test_stop_task_execution_marks_cancelled_and_cleans_repo():
    temp_dir = tempfile.mkdtemp()
    try:
        ensure_git_repo(temp_dir)
        task_id = "test_cancel_task_1"
        
        # Create uncommitted dirty file in repo
        dirty_file = Path(temp_dir) / "dirty_uncommitted.txt"
        dirty_file.write_text("temporary dirty work", encoding="utf-8")
        assert dirty_file.exists()

        # Register running task
        task_resp = TaskResponse(
            task_id=task_id,
            status="RUNNING",
            repo_path=temp_dir,
            task_description="Long running test task",
            target_type="software",
            attempts=1,
            max_attempts=3,
            steps=[],
        )
        TASKS_DB[task_id] = task_resp

        # Call stop execution
        res = stop_task_execution(task_id=task_id, repo_path=temp_dir)

        assert res["status"] == "CANCELLED"
        assert is_task_cancelled(task_id=task_id) is True
        assert TASKS_DB[task_id].status == "CANCELLED"
        assert "stopped by user" in TASKS_DB[task_id].error_message.lower()

        # Verify dirty file was cleaned on rollback
        assert not dirty_file.exists()

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def test_api_stop_task_endpoint():
    task_id = "test_api_cancel_task_2"
    task_resp = TaskResponse(
        task_id=task_id,
        status="RUNNING",
        repo_path="dummy_path",
        task_description="API cancel test",
        target_type="software",
        attempts=1,
        max_attempts=3,
        steps=[],
    )
    TASKS_DB[task_id] = task_resp

    response = client.post("/api/tasks/stop", json={"task_id": task_id})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "CANCELLED"
    assert data["success"] is True
    assert TASKS_DB[task_id].status == "CANCELLED"

