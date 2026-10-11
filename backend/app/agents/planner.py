import logging
from datetime import datetime, timezone
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, format_files_for_prompt
from app.tools.llm import get_llm_client
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.planner")

PLANNER_SYSTEM_PROMPT = """You are the Lead Software Architect inside the Crewline autonomous engineering platform.
Your job is to break down the user's software engineering task into a concise, concrete implementation blueprint.

INSTRUCTIONS:
1. Identify the exact files that must be created, modified, or deleted.
2. Outline the step-by-step logic and code changes required.
3. Call out edge cases, syntax nuances, and test/validation requirements.
4. Keep the plan clear, structured, and actionable for the Coder agent.
"""


def planner_node(state: CrewlineState) -> CrewlineState:
    """Planner agent node that generates an architectural blueprint before coding."""
    repo_path = state["repo_path"]
    task_desc = state["task_description"]
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")

    logger.info(f"Planner Agent creating blueprint for task {state['task_id']}")

    # Refresh file context from target repository
    files_map = get_repo_files(repo_path)
    state["file_context"] = files_map
    formatted_context = format_files_for_prompt(files_map)

    user_prompt = (
        f"TASK DESCRIPTION:\n{task_desc}\n\n"
        f"REPOSITORY CONTEXT:\n{formatted_context}\n\n"
        "Please provide the architectural implementation plan."
    )

    plan_text = ""
    if settings.MOCK_LLM or not settings.GEMINI_API_KEY:
        plan_text = (
            "1. Target: calc.py\n"
            "2. Modify 'divide' function to raise ValueError when b == 0.\n"
            "3. Change multiplication 'a * b' to division 'a / b'.\n"
            "4. Validate against test_calc.py test suite."
        )
    else:
        try:
            llm = get_llm_client(state.get("model_name") or settings.PLANNER_MODEL)
            messages = [
                SystemMessage(content=PLANNER_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt),
            ]
            response = llm.invoke(messages)
            plan_text = response.content if isinstance(response.content, str) else str(response.content)
        except Exception as e:
            logger.error(f"Planner LLM failed: {e}. Falling back to default plan.")
            plan_text = f"Implementation plan for: {task_desc}"

    state["plan"] = plan_text

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()
    step_record = {
        "step_number": step_number,
        "node": "planner",
        "status": "completed",
        "details": {
            "plan_summary": plan_text[:400] + ("..." if len(plan_text) > 400 else "")
        },
        "timestamp": timestamp,
    }
    steps.append(step_record)

    # Sync planner step with Convex
    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=step_number,
            node_name="planner",
            status="completed",
            details=step_record["details"],
            timestamp=timestamp,
        )

    state["steps"] = steps
    return state
