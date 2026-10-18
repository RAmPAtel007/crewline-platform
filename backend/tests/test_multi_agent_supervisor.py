import shutil
import tempfile
from pathlib import Path

from app.schemas.task import TaskRequest
from app.orchestrator.runner import execute_task_sync
from app.agents.supervisor import supervisor_node
from app.orchestrator.state import CrewlineState
from app.config import settings


def test_supervisor_decomposes_multi_agent_task():
    """Verify Supervisor dynamically creates subagents for composite multi-part tasks."""
    settings.MOCK_LLM = True

    with tempfile.TemporaryDirectory() as tmpdir:
        dummy_repo = Path(tmpdir)

        state: CrewlineState = {
            "task_id": "test-multi-01",
            "convex_run_id": None,
            "repo_path": str(dummy_repo),
            "task_description": "Build an HTML presentation page with an image of a panda",
            "target_type": "software",
            "model_name": "gemini-2.0-flash",
            "initial_commit": "HEAD",
            "file_context": {},
            "attempts": 0,
            "max_attempts": 3,
            "status": "RUNNING",
            "current_diff": "",
            "patch_error": None,
            "test_passed": False,
            "test_output": "",
            "history": [],
            "steps": [],
            "plan": None,
            "approval_required": False,
            "approval_reason": None,
            "review_report": None,
            "error_message": None,
            "subagents": None,
            "subagent_artifacts": {},
            "is_multi_agent": False,
        }

        updated_state = supervisor_node(state)

        assert updated_state["is_multi_agent"] is True
        assert updated_state["subagents"] is not None
        assert len(updated_state["subagents"]) == 2
        
        # Verify subagents roles & dependency
        roles = [sa["role"] for sa in updated_state["subagents"]]
        assert "asset_specialist" in roles
        assert "frontend_specialist" in roles
        
        frontend_sa = next(sa for sa in updated_state["subagents"] if sa["role"] == "frontend_specialist")
        assert "agent_asset" in frontend_sa["depends_on"]


def test_supervisor_single_agent_for_standard_bug_fix():
    """Verify Supervisor assigns a single code specialist for standard bug fixes."""
    settings.MOCK_LLM = True

    with tempfile.TemporaryDirectory() as tmpdir:
        state: CrewlineState = {
            "task_id": "test-single-01",
            "convex_run_id": None,
            "repo_path": str(tmpdir),
            "task_description": "Fix divide function in calc.py to properly handle zero division",
            "target_type": "software",
            "model_name": "gemini-2.0-flash",
            "initial_commit": "HEAD",
            "file_context": {},
            "attempts": 0,
            "max_attempts": 3,
            "status": "RUNNING",
            "current_diff": "",
            "patch_error": None,
            "test_passed": False,
            "test_output": "",
            "history": [],
            "steps": [],
            "plan": None,
            "approval_required": False,
            "approval_reason": None,
            "review_report": None,
            "error_message": None,
            "subagents": None,
            "subagent_artifacts": {},
            "is_multi_agent": False,
        }

        updated_state = supervisor_node(state)
        assert updated_state["is_multi_agent"] is False
        assert len(updated_state["subagents"]) == 1
        assert updated_state["subagents"][0]["role"] == "code_specialist"


def test_multi_agent_execution_collaboration_and_artifacts():
    """Verify that multiple sub-agents execute, exchange artifacts, and assemble final code."""
    settings.MOCK_LLM = True

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_toy = Path(tmpdir) / "panda_app"
        dest_toy.mkdir()

        # Test suite that validates the multi-agent output
        test_file = dest_toy / "test_panda_app.py"
        test_file.write_text(
            "from pathlib import Path\n\n"
            "def test_panda_page_created():\n"
            "    p = Path('index.html')\n"
            "    assert p.exists()\n"
            "    content = p.read_text(encoding='utf-8')\n"
            "    assert 'panda' in content.lower()\n"
            "    assert ('wikimedia' in content.lower() or 'unsplash' in content.lower() or 'http' in content.lower())\n",
            encoding="utf-8"
        )

        req = TaskRequest(
            repo_path_or_url=str(dest_toy),
            task_description="Build a responsive HTML page with an image of a panda",
            max_attempts=3,
        )

        response = execute_task_sync(req)

        # 1. Pipeline succeeded
        assert response.status == "SUCCESS"

        # 2. Subagents list populated in response
        assert response.subagents is not None
        assert len(response.subagents) == 2

        # 3. Inter-agent artifacts exchanged
        index_html = dest_toy / "index.html"
        assert index_html.exists(), "index.html should have been constructed by Frontend Specialist"
        content = index_html.read_text(encoding="utf-8")
        assert "panda" in content.lower()
        assert ("wikimedia" in content.lower() or "unsplash" in content.lower() or "http" in content.lower())

        # 4. Reviewer security scan ran on assembled code
        assert response.review_report is not None
        assert response.review_report["passed"] is True


def test_multi_agent_handles_custom_heading_and_multiple_animals():
    """Verify that multiple animal assets (panda and lion) and custom user headings are honored."""
    settings.MOCK_LLM = True

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_toy = Path(tmpdir) / "zoo_app"
        dest_toy.mkdir()

        req = TaskRequest(
            repo_path_or_url=str(dest_toy),
            task_description="Create an html page in the path i gave , the page must have heading Hi this is test and add panda and lion image in that",
            max_attempts=3,
        )

        response = execute_task_sync(req)
        assert response.status == "SUCCESS"

        index_html = dest_toy / "index.html"
        assert index_html.exists()
        content = index_html.read_text(encoding="utf-8")

        # Verify exact heading
        assert "Hi this is test" in content

        # Verify both images are present
        assert "panda" in content.lower()
        assert "lion" in content.lower()
