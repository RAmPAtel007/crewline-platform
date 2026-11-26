"""
Durable state: tasks, agent state and sessions survive a backend restart.

"Restart" is simulated with configure_store(same_path): the registries drop
their in-process caches and must rebuild everything from the SQLite file,
exactly as a freshly started backend would.
"""
import subprocess
from pathlib import Path

import pytest

from app.orchestrator.runner import (
    SESSIONS_DB,
    STATES_DB,
    TASKS_DB,
    init_task_run,
    is_task_cancelled,
    resume_task_after_approval,
    stop_task_execution,
)
from app.orchestrator.store import configure_store
from app.schemas.task import TaskRequest, TaskResponse
from app.tools.git_tools import ensure_git_repo


@pytest.fixture
def store_path(tmp_path):
    """Fresh store per test."""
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


def test_session_stop_does_not_cancel_the_next_turn(store_path, tmp_path):
    repo = _git_repo(tmp_path / "repo")
    stop_task_execution(session_id="sess-x")
    assert is_task_cancelled(session_id="sess-x")

    init_task_run(TaskRequest(repo_path_or_url=str(repo), task_description="next turn", session_id="sess-x"))

    assert not is_task_cancelled(session_id="sess-x")
