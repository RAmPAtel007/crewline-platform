import pytest
import tempfile
import shutil
from pathlib import Path

from app.orchestrator.runner import _run_resume_approval_pipeline, TASKS_DB, STATES_DB
from app.schemas.task import TaskResponse
from app.tools.approval_evaluator import evaluate_patch_risk, is_delete_all_request
from app.tools.git_tools import ensure_git_repo


def test_composite_delete_and_scaffold_creates_clean_project():
    temp_dir = tempfile.mkdtemp()
    try:
        ensure_git_repo(temp_dir)
        
        # 1. Seed old files in the repository
        old_file = Path(temp_dir) / "old_script.py"
        old_file.write_text("print('old')", encoding="utf-8")
        old_dir = Path(temp_dir) / "old_folder"
        old_dir.mkdir()
        (old_dir / "legacy.txt").write_text("legacy data", encoding="utf-8")

        assert (Path(temp_dir) / "old_script.py").exists()

        task_desc = "delete all files and create react app base"
        task_id = "test_sync_task_1"

        # Mock Task & State in DB
        task_resp = TaskResponse(
            task_id=task_id,
            status="WAITING_APPROVAL",
            repo_path=temp_dir,
            task_description=task_desc,
            target_type="software",
            attempts=1,
            max_attempts=3,
            steps=[],
        )
        TASKS_DB[task_id] = task_resp
        STATES_DB[task_id] = {
            "requires_testing": False,
            "subagent_artifacts": {"pending_scaffold": True},
        }

        diff_patch = (
            "# Repository Wipe & Scaffold\n"
            "diff --git a/ALL_FILES_AND_FOLDERS b/dev/null\n"
            "deleted file mode 100644\n"
            "--- a/ALL_FILES_AND_FOLDERS\n"
            "+++ /dev/null\n"
        )

        # 2. Execute approved synchronization pipeline
        res = _run_resume_approval_pipeline(
            task_id=task_id,
            repo_path=temp_dir,
            diff_patch=diff_patch,
            convex_run_id=None,
            task_desc=task_desc,
        )

        assert res.status == "SUCCESS"

        # 3. Verify old files were wiped
        assert not (Path(temp_dir) / "old_script.py").exists()
        assert not (Path(temp_dir) / "old_folder").exists()

        # 4. Verify fresh project was scaffolded and folder is NOT empty
        package_json = Path(temp_dir) / "package.json"
        index_html = Path(temp_dir) / "index.html"
        src_app = Path(temp_dir) / "src" / "App.jsx"

        assert package_json.exists(), "package.json must exist in the clean project"
        assert index_html.exists(), "index.html must exist in the clean project"
        assert src_app.exists(), "src/App.jsx must exist in the clean project"

    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)
