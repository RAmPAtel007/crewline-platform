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


def test_is_delete_folder_request():
    """Verify detection and name extraction of folder deletion requests."""
    from app.tools.approval_evaluator import is_delete_folder_request, extract_folder_name_from_task

    cases = [
        ("delete the tests folder", True, "tests"),
        ("delete folder my_docs", True, "my_docs"),
        ("remove folder called src/components", True, "src/components"),
        ("delete a folder", True, None),
        ("delete folder", True, None),
        ("Fix divide by zero in calc.py", False, None),
    ]

    for prompt, expected_is_del, expected_name in cases:
        assert is_delete_folder_request(prompt) is expected_is_del, f"Failed is_del for: {prompt}"
        if expected_name:
            assert extract_folder_name_from_task(prompt) == expected_name, f"Failed name for: {prompt}"


def test_delete_folder_by_task(tmp_path):
    """Test that delete_folder_by_task physically deletes targeted directory and stages git change."""
    from app.tools.git_tools import ensure_git_repo, delete_folder_by_task

    ensure_git_repo(str(tmp_path))
    target_folder = tmp_path / "docs"
    target_folder.mkdir()
    (target_folder / "guide.md").write_text("# Guide", encoding="utf-8")
    keep_file = tmp_path / "main.py"
    keep_file.write_text("print('hello')", encoding="utf-8")

    success, msg = delete_folder_by_task(str(tmp_path), "delete the docs folder")
    assert success is True
    assert not target_folder.exists()
    assert keep_file.exists()


def test_resume_task_after_approval_delete_folder(tmp_path):
    """Test that approving a delete folder task removes the directory and sets status to SUCCESS."""
    from app.tools.git_tools import ensure_git_repo

    ensure_git_repo(str(tmp_path))
    folder_to_delete = tmp_path / "old_assets"
    folder_to_delete.mkdir()
    (folder_to_delete / "pic.png").write_text("data", encoding="utf-8")

    task_id = "test-task-del-folder-888"
    TASKS_DB[task_id] = TaskResponse(
        task_id=task_id,
        convex_run_id=None,
        status="WAITING_APPROVAL",
        repo_path=str(tmp_path),
        task_description="delete the old_assets folder",
        target_type="software",
        attempts=1,
        max_attempts=3,
        created_at="2026-10-12T00:00:00Z",
    )
    STATES_DB[task_id] = {
        "initial_commit": "HEAD",
        "current_diff": "",
        "requires_testing": False,
    }

    resp = resume_task_after_approval(task_id, approved=True)
    assert resp.status == "SUCCESS"
    assert not folder_to_delete.exists()


