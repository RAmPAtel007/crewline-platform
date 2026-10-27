import pytest
import tempfile
from pathlib import Path
from app.orchestrator.state import CrewlineState
from app.agents.supervisor import detect_heuristic_archetype, supervisor_node
from app.agents.subagent_dispatcher import (
    _execute_research_specialist,
    _execute_writer_specialist,
    _execute_data_specialist,
    _execute_backend_specialist,
    subagent_dispatcher_node,
)
from app.orchestrator.graph import route_after_coder, route_approval_outcome, build_crewline_graph


def test_heuristic_archetype_cow_essay():
    task = "Create a txt file and write about cow in it"
    archetype, is_multi, req_test, req_rev, plan, subagents = detect_heuristic_archetype(task)
    assert archetype == "content"
    assert is_multi is True
    assert req_test is False
    assert req_rev is False
    assert len(subagents) == 2
    assert subagents[0]["role"] == "research_specialist"
    assert subagents[1]["role"] == "writer_specialist"


def test_heuristic_archetype_motor_agent():
    task = "Build an ai agent who fetches live price of a motor and shows it to me on dashboard"
    archetype, is_multi, req_test, req_rev, plan, subagents = detect_heuristic_archetype(task)
    assert archetype == "software_fullstack"
    assert is_multi is True
    assert req_test is True
    assert req_rev is True
    assert len(subagents) == 3
    assert subagents[0]["role"] == "data_specialist"
    assert subagents[1]["role"] == "backend_specialist"
    assert subagents[2]["role"] == "frontend_specialist"


def test_graph_routing_content_skips_reviewer_and_tester():
    state: CrewlineState = {
        "task_id": "test_1",
        "convex_run_id": None,
        "repo_path": "/tmp",
        "task_description": "Create a txt file and write about cow in it",
        "target_type": "software",
        "model_name": "test",
        "initial_commit": "abc",
        "file_context": {},
        "attempts": 1,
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
        "is_multi_agent": True,
        "codebase_index": None,
        "session_id": None,
        "session_turn": 1,
        "conversation_history": [],
        "task_archetype": "content",
        "requires_testing": False,
        "requires_review": False,
    }

    # After coder: should skip reviewer
    assert route_after_coder(state) == "skip_reviewer"

    # At approval: should complete with SUCCESS directly
    outcome = route_approval_outcome(state)
    assert outcome == "end_success"
    assert state["status"] == "SUCCESS"


def test_graph_routing_fullstack_proceeds_to_reviewer_and_tester():
    state: CrewlineState = {
        "task_id": "test_2",
        "convex_run_id": None,
        "repo_path": "/tmp",
        "task_description": "Build an ai agent who fetches live price of a motor and shows it to me on dashboard",
        "target_type": "software",
        "model_name": "test",
        "initial_commit": "abc",
        "file_context": {},
        "attempts": 1,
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
        "is_multi_agent": True,
        "codebase_index": None,
        "session_id": None,
        "session_turn": 1,
        "conversation_history": [],
        "task_archetype": "software_fullstack",
        "requires_testing": True,
        "requires_review": True,
    }

    assert route_after_coder(state) == "proceed_to_reviewer"
    assert route_approval_outcome(state) == "proceed_to_tester"


def test_subagent_dispatcher_cow_essay_execution():
    with tempfile.TemporaryDirectory() as tmp_dir:
        state: CrewlineState = {
            "task_id": "test_cow",
            "convex_run_id": None,
            "repo_path": tmp_dir,
            "task_description": "Create a txt file and write an essay about cow in it",
            "target_type": "software",
            "model_name": "test",
            "initial_commit": "abc",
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
            "subagents": [
                {
                    "id": "agent_research",
                    "name": "Research Specialist",
                    "role": "research_specialist",
                    "goal": "Gather facts on cow",
                    "depends_on": [],
                    "status": "pending",
                },
                {
                    "id": "agent_writer",
                    "name": "Content Writer Specialist",
                    "role": "writer_specialist",
                    "goal": "Write essay in cow.txt",
                    "depends_on": ["agent_research"],
                    "status": "pending",
                },
            ],
            "subagent_artifacts": {},
            "is_multi_agent": True,
            "codebase_index": None,
            "session_id": None,
            "session_turn": 1,
            "conversation_history": [],
            "task_archetype": "content",
            "requires_testing": False,
            "requires_review": False,
        }

        final_state = subagent_dispatcher_node(state)
        assert len(final_state["current_diff"]) > 0
        assert "cow.txt" in final_state["current_diff"] or "essay.txt" in final_state["current_diff"]
        
        # Verify file was actually written to disk
        created_files = list(Path(tmp_dir).glob("*.txt"))
        assert len(created_files) == 1
        content = created_files[0].read_text(encoding="utf-8")
        assert len(content) > 100
        assert "cow" in content.lower()


def test_subagent_dispatcher_motor_agent_execution():
    with tempfile.TemporaryDirectory() as tmp_dir:
        state: CrewlineState = {
            "task_id": "test_motor",
            "convex_run_id": None,
            "repo_path": tmp_dir,
            "task_description": "Build an ai agent who fetches live price of a motor and shows it to me on dashboard",
            "target_type": "software",
            "model_name": "test",
            "initial_commit": "abc",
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
            "subagents": [
                {
                    "id": "agent_data",
                    "name": "Live Price & Data Specialist",
                    "role": "data_specialist",
                    "goal": "Build motor price poller",
                    "depends_on": [],
                    "status": "pending",
                },
                {
                    "id": "agent_backend",
                    "name": "Backend API Specialist",
                    "role": "backend_specialist",
                    "goal": "Serve motor prices API",
                    "depends_on": ["agent_data"],
                    "status": "pending",
                },
                {
                    "id": "agent_frontend",
                    "name": "Dashboard UI Specialist",
                    "role": "frontend_specialist",
                    "goal": "Build live motor price dashboard",
                    "depends_on": ["agent_backend"],
                    "status": "pending",
                },
            ],
            "subagent_artifacts": {},
            "is_multi_agent": True,
            "codebase_index": None,
            "session_id": None,
            "session_turn": 1,
            "conversation_history": [],
            "task_archetype": "software_fullstack",
            "requires_testing": True,
            "requires_review": True,
        }

        final_state = subagent_dispatcher_node(state)
        assert (Path(tmp_dir) / "price_fetcher.py").exists()
        assert (Path(tmp_dir) / "server.py").exists()
        assert (Path(tmp_dir) / "index.html").exists()

        index_html = (Path(tmp_dir) / "index.html").read_text(encoding="utf-8")
        assert "Autonomous Motor Pricing Stream" in index_html
        assert "Mock Stream" in index_html
