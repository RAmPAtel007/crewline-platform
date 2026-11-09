import os
import shutil
import tempfile
import subprocess
from pathlib import Path
import pytest

from app.orchestrator.runner import revert_workspace_to_turn, SESSIONS_DB
from app.tools.git_tools import ensure_git_repo


@pytest.fixture
def temp_repo():
    """Creates a temporary initialized git repo for testing revert."""
    temp_dir = tempfile.mkdtemp(prefix="crewline_test_revert_")
    repo_path = Path(temp_dir)
    ensure_git_repo(str(repo_path))
    yield repo_path
    shutil.rmtree(temp_dir, ignore_errors=True)


def test_revert_workspace_restores_local_files_and_removes_newer_files(temp_repo):
    """
    Verifies that reverting to Turn 1:
    1. Restores modified files back to Turn 1 state.
    2. Deletes new files created in Turn 2.
    3. Leaves a clean working tree.
    """
    session_id = "test-sess-revert-123"

    # Turn 1: Create calc.py
    calc_file = temp_repo / "calc.py"
    calc_file.write_text("def add(a, b):\n    return a + b\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=str(temp_repo), check=True)
    subprocess.run(["git", "commit", "-m", "Crewline: Turn 1 Add calc"], cwd=str(temp_repo), check=True)

    res_turn1 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(temp_repo), capture_output=True, text=True)
    turn1_commit = res_turn1.stdout.strip()

    # Track in SESSIONS_DB
    SESSIONS_DB[session_id] = {
        "session_id": session_id,
        "repo_path": str(temp_repo),
        "turn": 1,
        "conversation_history": [
            {"turn": 1, "prompt": "Create add function", "status": "SUCCESS"}
        ],
        "applied_patches": [],
        "turn_commits": {1: turn1_commit},
    }

    # Turn 2: Modify calc.py and add helper.py
    calc_file.write_text("def add(a, b):\n    return a + b + 999\n", encoding="utf-8")
    helper_file = temp_repo / "helper.py"
    helper_file.write_text("def secret(): pass\n", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=str(temp_repo), check=True)
    subprocess.run(["git", "commit", "-m", "Crewline: Turn 2 Add helper"], cwd=str(temp_repo), check=True)

    res_turn2 = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(temp_repo), capture_output=True, text=True)
    turn2_commit = res_turn2.stdout.strip()

    SESSIONS_DB[session_id]["turn"] = 2
    SESSIONS_DB[session_id]["conversation_history"].append(
        {"turn": 2, "prompt": "Add helper and modify add", "status": "SUCCESS"}
    )
    SESSIONS_DB[session_id]["turn_commits"][2] = turn2_commit

    # Verify Turn 2 files exist before revert
    assert helper_file.exists()
    assert "999" in calc_file.read_text(encoding="utf-8")

    # EXECUTE REVERT TO TURN 1
    revert_result = revert_workspace_to_turn(
        repo_path=str(temp_repo),
        session_id=session_id,
        target_turn=1,
        target_commit_sha=turn1_commit,
    )

    assert revert_result["success"] is True

    # VERIFY DISK STATE:
    # 1. helper.py must be deleted from disk
    assert not helper_file.exists()

    # 2. calc.py must be restored to original Turn 1 contents
    assert "999" not in calc_file.read_text(encoding="utf-8")
    assert calc_file.read_text(encoding="utf-8") == "def add(a, b):\n    return a + b\n"

    # 3. Git working tree must be clean at Turn 1 commit
    current_head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(temp_repo), capture_output=True, text=True).stdout.strip()
    assert current_head == turn1_commit

    # 4. SESSIONS_DB memory must be trimmed
    assert SESSIONS_DB[session_id]["turn"] == 1
    assert len(SESSIONS_DB[session_id]["conversation_history"]) == 1
    assert 2 not in SESSIONS_DB[session_id]["turn_commits"]

