"""
Durable state, job queue and watchdog behaviour.

"Restart" is simulated with configure_store(same_path): the registries drop
their in-process caches and must rebuild everything from the SQLite file,
exactly as a freshly started backend would.
"""
import shutil
import subprocess
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.config import settings
from app.orchestrator import runner
from app.orchestrator.runner import (
    CANCELLED_TASKS,
    SESSIONS_DB,
    STATES_DB,
    TASKS_DB,
    init_task_run,
    is_task_cancelled,
    resume_task_after_approval,
    stop_task_execution,
)
from app.orchestrator.store import configure_store, get_store
from app.orchestrator.worker import get_worker_pool, sweep
from app.schemas.task import TaskRequest, TaskResponse
from app.tools.git_tools import ensure_git_repo

BENCHMARK_CALC = Path(__file__).resolve().parents[2] / "benchmarks" / "tasks" / "task_01_math_calculator"


@pytest.fixture
def store_path(tmp_path, monkeypatch):
    """Fresh store per test, with background workers stopped so they can't
    claim the jobs a test enqueues by hand."""
    get_worker_pool().stop()
    monkeypatch.setattr(settings, "EMBEDDED_WORKERS", False)
    path = str(tmp_path / "state.db")
    configure_store(path)
    return path


def _restart(path: str) -> None:
    configure_store(path)


def _git_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    ensure_git_repo(str(path))
    return path


def _task(task_id: str, status: str, repo: str, **extra) -> TaskResponse:
    return TaskResponse(
        task_id=task_id,
        status=status,
        repo_path=repo,
        task_description="test task",
        target_type="software",
        attempts=0,
        max_attempts=3,
        steps=[],
        **extra,
    )


# ------------------------------------------------------------- persistence
def test_registries_survive_restart(store_path):
    TASKS_DB["t1"] = _task("t1", "WAITING_APPROVAL", "repo")
    STATES_DB["t1"] = {"task_id": "t1", "initial_commit": "abc123", "subagent_artifacts": {"files": {"a.txt": "hi"}}}
    SESSIONS_DB["s1"] = {"session_id": "s1", "turn": 2, "conversation_history": [], "turn_commits": {1: "sha1", 2: "sha2"}}

    _restart(store_path)

    assert TASKS_DB["t1"].status == "WAITING_APPROVAL"
    assert STATES_DB["t1"]["subagent_artifacts"]["files"]["a.txt"] == "hi"
    assert SESSIONS_DB["s1"]["turn_commits"][2] == "sha2"  # int keys restored


def test_in_place_change_persists_after_save(store_path):
    TASKS_DB["t2"] = _task("t2", "RUNNING", "repo")
    TASKS_DB["t2"].status = "SUCCESS"
    TASKS_DB.save("t2")
    _restart(store_path)
    assert TASKS_DB["t2"].status == "SUCCESS"


def test_approval_works_after_restart(store_path, tmp_path):
    repo = _git_repo(tmp_path / "repo")
    initial = subprocess.run(["git", "rev-parse", "HEAD"], cwd=repo, capture_output=True, text=True).stdout.strip()
    (repo / "staged.txt").write_text("pending change", encoding="utf-8")

    TASKS_DB["t3"] = _task("t3", "WAITING_APPROVAL", str(repo), approval_required=True)
    STATES_DB["t3"] = {"task_id": "t3", "initial_commit": initial, "requires_testing": False}

    _restart(store_path)  # before this change, the task was lost here

    result = resume_task_after_approval("t3", approved=False)
    assert result.status == "ROLLED_BACK"
    assert not (repo / "staged.txt").exists()
    _restart(store_path)
    assert TASKS_DB["t3"].status == "ROLLED_BACK"


# ------------------------------------------------------------------- queue
def test_one_job_per_repo_at_a_time(store_path):
    store = get_store()
    a1 = store.enqueue_job("run_task", "a1", {}, "C:/repos/a")
    a2 = store.enqueue_job("run_task", "a2", {}, "C:/repos/a")
    b1 = store.enqueue_job("run_task", "b1", {}, "C:/repos/b")

    first = store.claim_job("w1")
    second = store.claim_job("w2")
    assert (first["id"], second["id"]) == (a1, b1)  # a2 waits: repo a is busy
    assert store.claim_job("w3") is None

    store.finish_job(a1, "done")
    third = store.claim_job("w3")
    assert third["id"] == a2


def test_stopping_a_queued_task_cancels_it_without_touching_the_repo(store_path, tmp_path):
    repo = _git_repo(tmp_path / "repo")
    other_work = repo / "in_progress.txt"  # e.g. another task running in this repo
    other_work.write_text("busy", encoding="utf-8")

    TASKS_DB["q1"] = _task("q1", "PENDING", str(repo))
    get_store().enqueue_job("run_task", "q1", {}, str(repo))

    res = stop_task_execution(task_id="q1", repo_path=str(repo))

    assert res["status"] == "CANCELLED"
    assert TASKS_DB["q1"].status == "CANCELLED"
    assert get_store().claim_job("w1") is None
    assert other_work.exists()


def test_session_stop_does_not_cancel_the_next_turn(store_path, tmp_path):
    repo = _git_repo(tmp_path / "repo")
    stop_task_execution(session_id="sess-x")
    assert is_task_cancelled(session_id="sess-x")

    init_task_run(TaskRequest(repo_path_or_url=str(repo), task_description="next turn", session_id="sess-x"))

    assert not is_task_cancelled(session_id="sess-x")


# ---------------------------------------------------------------- watchdog
def _make_stale(job_id: str) -> None:
    get_store()._conn().execute("UPDATE jobs SET heartbeat_at = 0, started_at = 0 WHERE id = ?", (job_id,))


def test_dead_worker_job_is_retried_then_failed(store_path, monkeypatch):
    monkeypatch.setattr(settings, "JOB_MAX_RETRIES", 1)
    store = get_store()
    TASKS_DB["d1"] = _task("d1", "RUNNING", "C:/repos/d")
    job_id = store.enqueue_job("run_task", "d1", {}, "C:/repos/d", max_retries=1)

    store.claim_job("dead-worker")
    _make_stale(job_id)
    result = sweep()
    assert result["retried"] == ["d1"]
    assert store.get_job(job_id)["status"] == "queued"
    assert TASKS_DB["d1"].status == "PENDING"

    assert store.claim_job("dead-again")["attempts"] == 2
    _make_stale(job_id)
    result = sweep()
    assert result["failed"] == ["d1"]
    assert store.get_job(job_id)["status"] == "failed"
    assert TASKS_DB["d1"].status == "FAILED"


def test_task_without_live_worker_is_failed(store_path):
    TASKS_DB["l1"] = _task("l1", "RUNNING", "C:/repos/l", created_at="2020-01-01T00:00:00+00:00")
    result = sweep()
    assert "l1" in result["failed"]
    assert TASKS_DB["l1"].status == "FAILED"


def test_running_task_with_fresh_heartbeat_is_left_alone(store_path):
    TASKS_DB["h1"] = _task("h1", "RUNNING", "C:/repos/h", created_at="2020-01-01T00:00:00+00:00")
    get_store().heartbeat_tasks(["h1"], "other-process")
    assert "h1" not in sweep()["failed"]
    assert TASKS_DB["h1"].status == "RUNNING"


def test_hung_task_times_out(store_path, monkeypatch):
    monkeypatch.setattr(settings, "TASK_TIMEOUT_SECONDS", 60)
    TASKS_DB["x1"] = _task("x1", "RUNNING", "C:/repos/x")
    get_store().heartbeat_tasks(["x1"], "other-process")
    get_store()._conn().execute("UPDATE heartbeats SET started_at = ? WHERE task_id = 'x1'", (time.time() - 120,))

    result = sweep()

    assert result["timed_out"] == ["x1"]
    assert TASKS_DB["x1"].status == "FAILED"
    assert "Timed out" in TASKS_DB["x1"].error_message
    assert CANCELLED_TASKS.reason("x1") == "timeout"
    assert sweep()["timed_out"] == []  # handled once


# -------------------------------------------------------------- end to end
def test_background_task_runs_through_the_queue(tmp_path, monkeypatch):
    if not BENCHMARK_CALC.exists():
        pytest.skip("benchmark calculator repo not found")
    monkeypatch.setattr(settings, "MOCK_LLM", True)
    monkeypatch.setattr(settings, "EMBEDDED_WORKERS", True)
    configure_store(str(tmp_path / "state.db"))

    repo = tmp_path / "calc"
    shutil.copytree(BENCHMARK_CALC, repo)
    client = TestClient(runner_app())

    res = client.post("/api/tasks", json={
        "repo_path_or_url": str(repo),
        "task_description": "Fix the divide function in calc.py to properly divide a by b and raise ValueError('Cannot divide by zero') when b == 0.",
        "max_attempts": 2,
        "background": True,
    })
    assert res.status_code == 200
    assert res.json()["status"] == "PENDING"
    task_id = res.json()["task_id"]

    deadline = time.time() + 90
    status = None
    while time.time() < deadline:
        status = client.get(f"/api/tasks/{task_id}").json()["status"]
        if status in ("SUCCESS", "FAILED", "ROLLED_BACK", "CANCELLED"):
            break
        time.sleep(0.5)

    assert status == "SUCCESS"
    # The task result is saved just before the worker marks its job done.
    while time.time() < deadline and get_store().job_stats()["done"] != 1:
        time.sleep(0.2)
    assert get_store().job_stats()["done"] == 1


def runner_app():
    from app.main import app
    return app
