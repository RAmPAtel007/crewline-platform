import logging
from app.orchestrator.state import CrewlineState
from app.agents.supervisor import supervisor_node

logger = logging.getLogger("crewline.planner")


def planner_node(state: CrewlineState) -> CrewlineState:
    """Planner node acting as the Lead Supervisor for task analysis and subagent decomposition."""
    logger.info(f"Executing Planner/Supervisor node for task {state['task_id']}")
    state = supervisor_node(state)
    
    # Ensure the latest step has node="planner" for backward compatibility
    if state.get("steps"):
        state["steps"][-1]["node"] = "planner"

    return state
