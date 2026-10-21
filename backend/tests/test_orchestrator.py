import shutil
import tempfile
from pathlib import Path

from app.schemas.task import TaskRequest
from app.orchestrator.runner import execute_task_sync
from app.config import settings


def test_state_machine_fixes_toy_bug():
    """Verify that Crewline state machine runs coder -> tester and fixes the bug."""
    # Ensure MOCK_LLM is enabled for deterministic unit testing
    settings.MOCK_LLM = True

    source_toy = Path(__file__).resolve().parent.parent.parent / "toy_repos" / "math_calculator"

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_toy = Path(tmpdir) / "math_calculator"
        shutil.copytree(source_toy, dest_toy)

        req = TaskRequest(
            repo_path_or_url=str(dest_toy),
            task_description="Fix the divide function in calc.py to properly divide a by b and raise ValueError on division by zero",
            max_attempts=3,
        )

        response = execute_task_sync(req)

        assert response.status == "SUCCESS"
        assert response.attempts == 1
        assert response.applied_patch is not None
        assert "diff --git a/calc.py b/calc.py" in response.applied_patch
        assert len(response.steps) >= 5
        assert response.steps[0].node == "codebase_indexer"
        assert response.steps[1].node == "planner"
        assert response.steps[2].node == "coder"
        assert response.steps[3].node == "reviewer"
        assert response.steps[4].node == "tester"
        assert response.review_report is not None
        assert response.review_report["passed"] is True
