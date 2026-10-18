import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, format_files_for_prompt
from app.tools.llm import get_llm_client
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.supervisor")

SUPERVISOR_SYSTEM_PROMPT = """You are the Lead Autonomous Supervisor and Engineering Director inside the Crewline platform.
Your task is to analyze the engineering objective and determine if it requires a single specialized agent or decomposing into a dynamic team of collaborating sub-agents.

Return valid JSON with:
{
  "is_multi_agent": boolean,
  "plan_summary": "High-level summary of what needs to be done",
  "subagents": [
    {
      "id": "unique_snake_case_id",
      "name": "Human-readable role name (e.g. Asset & Media Specialist, Frontend UI Specialist, API Engineer)",
      "role": "asset_specialist | frontend_specialist | backend_specialist | code_specialist",
      "goal": "Clear actionable instruction for what this sub-agent must produce",
      "depends_on": ["list_of_ids_this_agent_depends_on_for_input"]
    }
  ]
}

Examples:
- "Build an HTML page with an image of a panda":
  Requires 2 collaborating sub-agents:
  1. id: "agent_asset", name: "Asset & Media Specialist", role: "asset_specialist", goal: "Obtain high-quality panda image asset/URL and metadata", depends_on: []
  2. id: "agent_frontend", name: "Frontend UI Specialist", role: "frontend_specialist", goal: "Create styled HTML page embedding the panda asset from Asset Specialist", depends_on: ["agent_asset"]

- "Fix divide by zero in calc.py":
  Requires 1 sub-agent:
  1. id: "agent_code", name: "Code Implementation Specialist", role: "code_specialist", goal: "Fix division bug and add zero check", depends_on: []
"""


def supervisor_node(state: CrewlineState) -> CrewlineState:
    """Supervisor node that analyzes task complexity and decomposes into sub-agents."""
    task_desc = state["task_description"]
    repo_path = state["repo_path"]
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")

    logger.info(f"Supervisor Agent evaluating task decomposition for {state['task_id']}")

    # Refresh file context
    files_map = get_repo_files(repo_path)
    state["file_context"] = files_map
    formatted_context = format_files_for_prompt(files_map)

    is_multi_agent = False
    plan_summary = ""
    subagents: List[Dict[str, Any]] = []

    task_lower = task_desc.lower()
    multi_agent_triggers = [
        "panda", "lion", "tiger", "elephant", "animal", "image", "asset", "picture", 
        "photo", "html", "web page", "frontend and backend", "multi-agent", "collaborat"
    ]

    def _build_default_fleet():
        matched_animals = [a for a in ["panda", "lion", "tiger", "elephant"] if a in task_lower]
        asset_desc = f" ({', '.join(matched_animals)})" if matched_animals else ""
        return (
            True,
            (
                "Multi-Agent Dynamic Execution Plan:\n"
                f"1. [Asset & Media Specialist] fetches and downloads high-resolution verified image assets{asset_desc}.\n"
                "2. [Frontend UI Specialist] receives asset artifacts and constructs styled responsive HTML interface."
            ),
            [
                {
                    "id": "agent_asset",
                    "name": "Asset & Media Specialist",
                    "role": "asset_specialist",
                    "goal": f"Search, fetch, and download verified local image assets{asset_desc}.",
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {}
                },
                {
                    "id": "agent_frontend",
                    "name": "Frontend UI Specialist",
                    "role": "frontend_specialist",
                    "goal": "Build an HTML presentation page embedding the assets provided by Asset Specialist.",
                    "depends_on": ["agent_asset"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {}
                }
            ]
        )

    def _build_single_fleet():
        return (
            False,
            f"Single-Agent Targeted Execution: Focus on direct implementation for: {task_desc}",
            [
                {
                    "id": "agent_code",
                    "name": "Code Implementation Specialist",
                    "role": "code_specialist",
                    "goal": task_desc,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {}
                }
            ]
        )

    if settings.MOCK_LLM or not settings.GEMINI_API_KEY:
        if any(trigger in task_lower for trigger in multi_agent_triggers):
            is_multi_agent, plan_summary, subagents = _build_default_fleet()
        else:
            is_multi_agent, plan_summary, subagents = _build_single_fleet()
    else:
        # Query Gemini for decomposition
        try:
            llm = get_llm_client(state.get("model_name") or settings.PLANNER_MODEL)
            prompt = (
                f"TASK OBJECTIVE:\n{task_desc}\n\n"
                f"REPOSITORY FILES:\n{formatted_context}\n\n"
                "Analyze and return JSON decomposition."
            )
            messages = [
                SystemMessage(content=SUPERVISOR_SYSTEM_PROMPT),
                HumanMessage(content=prompt)
            ]
            response = llm.invoke(messages)
            content = response.content if isinstance(response.content, str) else str(response.content)

            # Strip markdown code blocks if wrapped
            clean_json = content.strip()
            if clean_json.startswith("```"):
                clean_json = clean_json.split("\n", 1)[1]
                if clean_json.endswith("```"):
                    clean_json = clean_json.rsplit("```", 1)[0]
            clean_json = clean_json.strip()

            parsed = json.loads(clean_json)
            is_multi_agent = parsed.get("is_multi_agent", False)
            plan_summary = parsed.get("plan_summary", "Autonomous execution plan.")
            raw_subagents = parsed.get("subagents", [])

            for sa in raw_subagents:
                subagents.append({
                    "id": sa.get("id", f"agent_{len(subagents)+1}"),
                    "name": sa.get("name", "Specialist Agent"),
                    "role": sa.get("role", "code_specialist"),
                    "goal": sa.get("goal", task_desc),
                    "depends_on": sa.get("depends_on", []),
                    "status": "pending",
                    "output": None,
                    "artifacts": {}
                })
        except Exception as e:
            logger.warning(f"Supervisor LLM decomposition fallback to heuristic: {e}")
            if any(trigger in task_lower for trigger in multi_agent_triggers):
                is_multi_agent, plan_summary, subagents = _build_default_fleet()
            else:
                is_multi_agent, plan_summary, subagents = _build_single_fleet()

    # Populate state
    state["plan"] = plan_summary
    state["is_multi_agent"] = is_multi_agent
    state["subagents"] = subagents
    state["subagent_artifacts"] = {}

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()
    step_record = {
        "step_number": step_number,
        "node": "supervisor",
        "status": "completed",
        "details": {
            "is_multi_agent": is_multi_agent,
            "subagents_count": len(subagents),
            "subagents": [
                {
                    "id": sa["id"],
                    "name": sa["name"],
                    "role": sa["role"],
                    "goal": sa["goal"],
                    "depends_on": sa["depends_on"]
                }
                for sa in subagents
            ],
            "plan_summary": plan_summary,
        },
        "timestamp": timestamp
    }
    steps.append(step_record)

    # Sync with Convex
    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=step_number,
            node_name="supervisor",
            status="completed",
            details=step_record["details"],
            timestamp=timestamp
        )

    state["steps"] = steps
    return state
