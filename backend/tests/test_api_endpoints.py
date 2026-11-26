import shutil
import tempfile
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.config import settings

client = TestClient(app)


def test_health_endpoint():
    """Verify health check returns online status and app metadata."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert data["app"] == "Crewline"
    assert "version" in data


def test_create_and_fetch_task_sync():
    """Verify creating a task synchronously through FastAPI with sync=true."""
    settings.MOCK_LLM = True

    source_toy = Path(__file__).resolve().parent.parent.parent / "toy_repos" / "math_calculator"

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_toy = Path(tmpdir) / "math_calculator"
        shutil.copytree(source_toy, dest_toy)

        payload = {
            "repo_path_or_url": str(dest_toy),
            "task_description": "Fix divide in calc.py so that it divides a by b",
            "target_type": "software",
            "max_attempts": 3,
        }

        # 1. POST /api/tasks?sync=true
        res = client.post("/api/tasks?sync=true", json=payload)
        assert res.status_code == 200
        task_data = res.json()

        assert task_data["status"] == "SUCCESS"
        assert task_data["attempts"] == 1
        assert "task_id" in task_data

        task_id = task_data["task_id"]

        # 2. GET /api/tasks/{task_id}
        res_get = client.get(f"/api/tasks/{task_id}")
        assert res_get.status_code == 200
        assert res_get.json()["task_id"] == task_id
        assert res_get.json()["status"] == "SUCCESS"

        # 3. GET /api/tasks
        res_list = client.get("/api/tasks")
        assert res_list.status_code == 200
        all_tasks = res_list.json()
        assert any(t["task_id"] == task_id for t in all_tasks)


def test_create_task_async_execution():
    """Verify creating an async task returns RUNNING immediately and finishes in background."""
    settings.MOCK_LLM = True

    source_toy = Path(__file__).resolve().parent.parent.parent / "toy_repos" / "math_calculator"

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_toy = Path(tmpdir) / "math_calculator"
        shutil.copytree(source_toy, dest_toy)

        payload = {
            "repo_path_or_url": str(dest_toy),
            "task_description": "Fix divide in calc.py so that it divides a by b",
            "target_type": "software",
            "max_attempts": 3,
            "background": True,
        }

        # 1. POST /api/tasks (Async by default)
        res = client.post("/api/tasks", json=payload)
        assert res.status_code == 200
        task_data = res.json()

        # Queued for the worker pool, not run inside the request
        assert task_data["status"] == "PENDING"
        assert "task_id" in task_data
        task_id = task_data["task_id"]

        # 2. GET /api/tasks/{task_id} until a worker finishes it
        import time
        from app.orchestrator.store import get_store
        deadline = time.time() + 90
        while time.time() < deadline:
            res_get = client.get(f"/api/tasks/{task_id}")
            if res_get.json()["status"] in ("SUCCESS", "FAILED", "ROLLED_BACK", "CANCELLED"):
                break
            time.sleep(0.5)
        # The status is saved just before the worker's final git commit; wait for
        # the worker to release the job before the temp repo is deleted.
        while time.time() < deadline and get_store().active_job_for_task(task_id):
            time.sleep(0.2)
        assert res_get.status_code == 200
        assert res_get.json()["task_id"] == task_id
        assert res_get.json()["status"] == "SUCCESS"
        assert res_get.json()["attempts"] == 1


def test_api_tasks_revert_endpoint():
    """Verify POST /api/tasks/revert successfully triggers workspace rollback."""
    source_toy = Path(__file__).resolve().parent.parent.parent / "toy_repos" / "math_calculator"

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_toy = Path(tmpdir) / "math_calculator"
        shutil.copytree(source_toy, dest_toy)

        payload = {
            "session_id": "test-api-revert-sess",
            "repo_path": str(dest_toy),
            "target_turn": 1,
        }

        res = client.post("/api/tasks/revert", json=payload)
        assert res.status_code == 200
        data = res.json()
        assert data["success"] is True
        assert data["target_turn"] == 1
        assert "git_message" in data
