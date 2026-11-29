import logging
from datetime import datetime, timezone
from langgraph.graph import StateGraph, END

from app.orchestrator.state import CrewlineState
from app.agents.planner import planner_node
from app.agents.coder import coder_node
from app.agents.subagent_dispatcher import subagent_dispatcher_node
from app.agents.reviewer import reviewer_node
from app.agents.approval import approval_node
from app.agents.tester import tester_node
from app.agents.guardrail import guardrail_node, route_after_guardrail
from app.agents.researcher import research_node
from app.tools.git_tools import rollback_repo
from app.tools.llm_usage import budget_exhausted
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.graph")


def rollback_node(state: CrewlineState) -> CrewlineState:
    """Rollback node that discards changes and resets repository if max attempts are reached."""
    repo_path = state["repo_path"]
    commit_sha = state.get("initial_commit")
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")

    logger.warning(f"Max attempts exceeded ({state.get('attempts')}). Executing rollback for task {state['task_id']}")

    success, msg = rollback_repo(repo_path, commit_sha)
    state["status"] = "ROLLED_BACK"
    if budget_exhausted(state.get("task_id")):
        state["error_message"] = (
            f"LLM call budget used up ({settings.MAX_LLM_CALLS_PER_TASK} calls) before the tests passed. "
            "Changes were rolled back."
        )
    else:
        state["error_message"] = f"Failed to solve task within {state.get('max_attempts')} attempts. Changes were rolled back."

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()
    step_record = {
        "step_number": step_number,
        "node": "rollback",
        "status": "completed" if success else "failed",
        "details": {
            "rollback_success": success,
            "message": msg
        },
        "timestamp": timestamp
    }
    steps.append(step_record)

    # Sync rollback step with Convex
    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=step_number,
            node_name="rollback",
            status=step_record["status"],
            details=step_record["details"],
            timestamp=timestamp
        )

    state["steps"] = steps
    return state


def route_tester_outcome(state: CrewlineState) -> str:
    """Deterministic routing edge evaluating test outcome and attempt limits."""
    test_passed = state.get("test_passed", False)
    attempts = state.get("attempts", 0)
    max_attempts = state.get("max_attempts", 3)

    if test_passed:
        state["status"] = "SUCCESS"
        logger.info(f"Task {state['task_id']} passed tests successfully!")
        return "end_success"

    if budget_exhausted(state.get("task_id")):
        logger.warning(f"Task {state['task_id']} hit its LLM call budget. Transitioning to rollback.")
        return "trigger_rollback"

    if attempts < max_attempts:
        logger.info(f"Task {state['task_id']} test failed. Retrying (Attempt {attempts + 1}/{max_attempts})...")
        return "retry_coder"

    logger.warning(f"Task {state['task_id']} failed after {attempts} attempts. Transitioning to rollback.")
    return "trigger_rollback"


def route_after_coder(state: CrewlineState) -> str:
    """Routes to reviewer if review is required, otherwise directly to approval."""
    if state.get("status") == "CANCELLED":
        return "halt_cancelled"
    if not state.get("requires_review", True):
        logger.info(f"Task {state.get('task_id', 'unknown')}: requires_review is False. Skipping reviewer node.")
        return "skip_reviewer"
    return "proceed_to_reviewer"


def route_approval_outcome(state: CrewlineState) -> str:
    """Routes to END if human approval is required, otherwise proceeds to testing or completes directly."""
    if state.get("status") == "CANCELLED":
        return "pause_for_human"
    if state.get("status") == "WAITING_APPROVAL":
        logger.info(f"Task {state.get('task_id', 'unknown')} pausing for human approval.")
        return "pause_for_human"
    if not state.get("requires_testing", True):
        logger.info(f"Task {state.get('task_id', 'unknown')}: requires_testing is False. Finalizing with SUCCESS.")
        state["status"] = "SUCCESS"
        return "end_success"
    return "proceed_to_tester"


def build_crewline_graph(entry: str = "guardrail") -> StateGraph:
    """Constructs and compiles the Crewline LangGraph state machine.

    entry="guardrail" runs the full pipeline. entry="coder" re-enters at the
    coder with the saved state, which is how a human "request changes" revision
    reruns the work without re-planning.
    """
    workflow = StateGraph(CrewlineState)

    # Register Nodes
    workflow.add_node("guardrail", guardrail_node)
    workflow.add_node("planner", planner_node)
    workflow.add_node("researcher", lambda s: research_node(s))
    workflow.add_node("coder", subagent_dispatcher_node)
    workflow.add_node("reviewer", reviewer_node)
    workflow.add_node("approval", approval_node)
    workflow.add_node("tester", tester_node)
    workflow.add_node("rollback", rollback_node)

    workflow.set_entry_point(entry)

    # Input guardrail: blocked requests end before any agent runs
    workflow.add_conditional_edges(
        "guardrail",
        route_after_guardrail,
        {"allowed": "planner", "blocked": END},
    )

    # Planner -> MCP research (no-op without usable MCP servers) -> coder
    workflow.add_edge("planner", "researcher")
    workflow.add_edge("researcher", "coder")

    # Conditional routing after coder (skip reviewer on content/workspace archetypes)
    workflow.add_conditional_edges(
        "coder",
        route_after_coder,
        {
            "proceed_to_reviewer": "reviewer",
            "skip_reviewer": "approval",
            "halt_cancelled": END,
        }
    )
    workflow.add_edge("reviewer", "approval")

    # Conditional approval branching (skip tester on content/workspace archetypes)
    workflow.add_conditional_edges(
        "approval",
        route_approval_outcome,
        {
            "pause_for_human": END,
            "proceed_to_tester": "tester",
            "end_success": END,
        }
    )

    # Conditional testing branching
    workflow.add_conditional_edges(
        "tester",
        route_tester_outcome,
        {
            "end_success": END,
            "retry_coder": "coder",
            "trigger_rollback": "rollback"
        }
    )

    workflow.add_edge("rollback", END)

    return workflow.compile()

