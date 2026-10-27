import pytest
from app.tools.approval_evaluator import evaluate_patch_risk
from app.agents.approval import approval_node
from app.orchestrator.graph import route_approval_outcome
from app.orchestrator.runner import resume_task_after_approval, TASKS_DB, STATES_DB
from app.schemas.task import TaskResponse


def test_evaluate_patch_risk_overwrite():
    """Test that creating a 'new file' that overwrites an existing file triggers human approval."""
    diff_overwrite = """diff --git a/index.js b/index.js
--- a/index.js
+++ b/index.js
@@ -1,3 +1,3 @@
-const old = 1;
+const brandNew = 2;
"""
    # Case A: Detected via git diff header (--- a/index.js)
    needs_approval, reason = evaluate_patch_risk(
        task_description="create a completely new file named index.js",
        diff_patch=diff_overwrite,
        repo_files={},
    )
    assert needs_approval is True
    assert "Overwriting existing file 'index.js'" in reason

    # Case B: Detected via repo_files dictionary
    needs_approval2, reason2 = evaluate_patch_risk(
        task_description="create a new file named index.js",
        diff_patch=diff_overwrite,
        repo_files={"index.js": "const old = 1;"},
    )
    assert needs_approval2 is True


def test_evaluate_patch_risk_brand_new_file_bypasses():
    """Test that creating an actually new file does NOT require approval."""
    diff_brand_new = """diff --git a/index.js b/index.js
--- /dev/null
+++ b/index.js
@@ -0,0 +1,3 @@
+const brandNew = 2;
"""
    needs_approval, reason = evaluate_patch_risk(
        task_description="create a completely new file named index.js",
        diff_patch=diff_brand_new,
        repo_files={},
    )
    assert needs_approval is False
    assert reason is None


def test_evaluate_patch_risk_delete_requires_approval():
    """Any file deletion must halt and request explicit user confirmation."""
    diff_delete = """diff --git a/sam.txt b/sam.txt
deleted file mode 100644
--- a/sam.txt
+++ /dev/null
"""
    needs_approval, reason = evaluate_patch_risk(
        task_description="delete sam.txt",
        diff_patch=diff_delete,
        repo_files={},
    )
    assert needs_approval is True
    assert "Are you sure you want to delete 'sam.txt'?" in reason


def test_evaluate_patch_risk_unprompted_delete_requires_approval():
    """Unprompted deletions also halt the pipeline and require approval."""
    diff_delete = """diff --git a/sam.txt b/sam.txt
deleted file mode 100644
--- a/sam.txt
+++ /dev/null
"""
    needs_approval, reason = evaluate_patch_risk(
        task_description="refactor math module to improve performance",
        diff_patch=diff_delete,
        repo_files={},
    )
    assert needs_approval is True
    assert "Are you sure you want to delete 'sam.txt'?" in reason


def test_route_approval_outcome():
    """Routing correctly directs to pause_for_human when waiting for approval."""
    state_waiting = {"status": "WAITING_APPROVAL"}
    assert route_approval_outcome(state_waiting) == "pause_for_human"

    state_proceed = {"status": "RUNNING"}
    assert route_approval_outcome(state_proceed) == "proceed_to_tester"


def test_resume_task_after_approval_rejection(tmp_path):
    """Test that rejecting a task marks it ROLLED_BACK."""
    task_id = "test-task-123"
    TASKS_DB[task_id] = TaskResponse(
        task_id=task_id,
        convex_run_id=None,
        status="WAITING_APPROVAL",
        repo_path=str(tmp_path),
        task_description="create a completely new file named index.js",
        target_type="software",
        attempts=1,
        max_attempts=3,
        created_at="2026-10-12T00:00:00Z",
    )
    STATES_DB[task_id] = {
        "initial_commit": "HEAD",
        "current_diff": "",
    }

    resp = resume_task_after_approval(task_id, approved=False)
    assert resp.status == "ROLLED_BACK"
    assert "rejected by human reviewer" in resp.error_message


def test_evaluate_patch_risk_delete_all_prompt():
    """Verify that delete all requests trigger approval with the specific delete-all message."""
    prompts = [
        "delete all the folders and text files as well i want this folder to be empty okay ?",
        "delete all the files from this folder",
        "wipe repository completely",
        "remove all files and folders",
    ]
    for prompt in prompts:
        needs_appr, reason = evaluate_patch_risk(
            task_description=prompt,
            diff_patch="",
            repo_files={},
        )
        assert needs_appr is True, f"Failed for prompt: {prompt}"
        assert "delete all files and folders" in reason


def test_evaluate_patch_risk_space_in_path_not_truncated():
    """Verify that path containing spaces is not truncated to first word."""
    diff_patch = """diff --git a/New folder/kk b/New folder/kk
deleted file mode 100644
--- a/New folder/kk
+++ /dev/null
"""
    needs_appr, reason = evaluate_patch_risk(
        task_description="delete kk in New folder",
        diff_patch=diff_patch,
        repo_files={},
    )
    assert needs_appr is True
    assert "Are you sure you want to delete 'New'?" not in reason
    assert "New folder/kk" in reason


def test_resume_task_after_approval_delete_all(tmp_path):
    """Test that approving a delete-all task wipes repo contents."""
    from app.tools.git_tools import ensure_git_repo
    ensure_git_repo(str(tmp_path))
    (tmp_path / "hello.txt").write_text("world", encoding="utf-8")
    sub = tmp_path / "subdir"
    sub.mkdir()
    (sub / "nested.txt").write_text("nested", encoding="utf-8")

    task_id = "test-task-wipe-999"
    TASKS_DB[task_id] = TaskResponse(
        task_id=task_id,
        convex_run_id=None,
        status="WAITING_APPROVAL",
        repo_path=str(tmp_path),
        task_description="delete all the files and folders from this repository",
        target_type="software",
        attempts=1,
        max_attempts=3,
        created_at="2026-10-12T00:00:00Z",
    )
    STATES_DB[task_id] = {
        "initial_commit": "HEAD",
        "current_diff": "",
    }

    resp = resume_task_after_approval(task_id, approved=True)
    assert resp.status == "SUCCESS"
    assert not (tmp_path / "hello.txt").exists()
    assert not sub.exists()
    assert (tmp_path / ".git").exists()

