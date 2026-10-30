import re
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, format_files_for_prompt
from app.tools.approval_evaluator import is_delete_all_request, is_delete_folder_request, extract_folder_name_from_task
from app.tools.llm import get_llm_client
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.supervisor")

SUPERVISOR_SYSTEM_PROMPT = """You are the Lead Autonomous Supervisor and Engineering Director inside the Crewline platform.
Your task is to analyze the user objective and construct an adaptive, dynamically tailored execution team and workflow.
Do NOT use generic or static pipelines. Every task gets its own specific task archetype, specialized agent team, and pipeline stages.

Task Archetypes:
1. "content": For writing essays, documentation, text files (.txt), creative writing, stories, readme files, or research notes.
   - requires_testing: false (No test suite / Docker sandbox needed)
   - requires_review: false (No security AST scan needed)
   - Typically decomposes into a Research Specialist (outlining facts/structure) and a Content Writer Specialist (drafting full content into target file).

2. "software_fullstack": For multi-tier web apps, live agent dashboards, price fetchers, APIs + UI, real-time monitors.
   - requires_testing: true (Automated verification)
   - requires_review: true (Security and AST verification)
   - Decomposes into specialized collaborating agents (e.g., Live Data/Price Fetcher, Backend API Specialist, Dashboard UI Specialist).

3. "bugfix": For fixing bugs, syntax errors, logic problems, or refactoring in existing code files.
   - requires_testing: true
   - requires_review: true
   - Typically a focused Code Implementation Specialist.

4. "workspace_management": For deleting all files, repository wipe, cleanups, git remote sync.
   - requires_testing: false
   - requires_review: false

Return valid JSON with:
{
  "task_archetype": "content | software_fullstack | bugfix | workspace_management",
  "is_multi_agent": boolean,
  "requires_testing": boolean,
  "requires_review": boolean,
  "plan_summary": "High-level summary of what will be built and by whom",
  "subagents": [
    {
      "id": "unique_snake_case_id",
      "name": "Human-readable role name",
      "role": "research_specialist | writer_specialist | data_specialist | backend_specialist | frontend_specialist | asset_specialist | code_specialist",
      "goal": "Clear actionable instruction for what this sub-agent must produce",
      "depends_on": ["list_of_agent_ids_for_input"]
    }
  ]
}

Examples:
- "Build an ai agent who fetches live price of a motor and shows it to me on dashboard":
  {
    "task_archetype": "software_fullstack",
    "is_multi_agent": true,
    "requires_testing": true,
    "requires_review": true,
    "plan_summary": "Multi-agent fleet: 1. Live Data Fetcher builds motor price poller, 2. Backend API serves price streams, 3. Frontend constructs live monitoring dashboard.",
    "subagents": [
      {
        "id": "agent_data",
        "name": "Live Price & Data Specialist",
        "role": "data_specialist",
        "goal": "Build motor price poller and stream generator with realistic live pricing",
        "depends_on": []
      },
      {
        "id": "agent_backend",
        "name": "Backend API Specialist",
        "role": "backend_specialist",
        "goal": "Create server endpoints and service to serve motor prices to client",
        "depends_on": ["agent_data"]
      },
      {
        "id": "agent_frontend",
        "name": "Dashboard UI Specialist",
        "role": "frontend_specialist",
        "goal": "Construct responsive real-time dashboard UI displaying live motor price cards and charts",
        "depends_on": ["agent_backend"]
      }
    ]
  }

- "Create a txt file and write an essay about cow in it":
  {
    "task_archetype": "content",
    "is_multi_agent": true,
    "requires_testing": false,
    "requires_review": false,
    "plan_summary": "Content creation workflow: Research Specialist gathers facts on cows, then Content Writer drafts comprehensive formatted essay into target text file.",
    "subagents": [
      {
        "id": "agent_research",
        "name": "Research & Knowledge Specialist",
        "role": "research_specialist",
        "goal": "Gather historical, agricultural, and cultural facts about cows and outline essay structure",
        "depends_on": []
      },
      {
        "id": "agent_writer",
        "name": "Content Writer Specialist",
        "role": "writer_specialist",
        "goal": "Draft full 400+ word essay and format directly into requested text file",
        "depends_on": ["agent_research"]
      }
    ]
  }

- "Fix divide by zero in calc.py":
  {
    "task_archetype": "bugfix",
    "is_multi_agent": false,
    "requires_testing": true,
    "requires_review": true,
    "plan_summary": "Targeted bug fix in calc.py with automated unit test verification.",
    "subagents": [
      {
        "id": "agent_code",
        "name": "Code Implementation Specialist",
        "role": "code_specialist",
        "goal": "Fix divide by zero bug in calc.py and add zero divisor validation",
        "depends_on": []
      }
    ]
  }
"""


def detect_heuristic_archetype(task_desc: str) -> Tuple[str, bool, bool, bool, str, List[Dict[str, Any]]]:
    """
    Fallback deterministic heuristic when LLM is unavailable or for instant classification.
    Returns: (task_archetype, is_multi_agent, requires_testing, requires_review, plan_summary, subagents)
    """
    t = task_desc.lower()

    # 1. Workspace / Wipe / Folder Deletion
    if is_delete_all_request(task_desc) or is_delete_folder_request(task_desc) or re.search(r"\b(delete\s+all|wipe|clean\s+workspace|empty\s+this\s+folder)\b", t):
        folder_target = extract_folder_name_from_task(task_desc) or "folder"
        plan_msg = (
            "Workspace Management: Clean and wipe all files from target repository upon human approval."
            if is_delete_all_request(task_desc)
            else f"Workspace Management: Permanently delete target folder '{folder_target}' from repository upon human approval."
        )
        return (
            "workspace_management",
            False,
            False,
            False,
            plan_msg,
            [
                {
                    "id": "agent_workspace",
                    "name": "Workspace Cleanup Specialist",
                    "role": "code_specialist",
                    "goal": task_desc,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                }
            ],
        )

    # 2. Content / Essay / Docs
    is_content = (
        bool(re.search(r"\b(essay|poem|story|article|blog|txt\b|markdown|readme|write\s+about|documentation|notes)\b", t))
        and not any(code_kw in t for code_kw in ["pytest", "def ", "class ", "api", "endpoint", "flask", "fastapi"])
    )
    if is_content:
        return (
            "content",
            True,
            False,
            False,
            f"Content & Research Workflow: Research topic and draft comprehensive text for: {task_desc}",
            [
                {
                    "id": "agent_research",
                    "name": "Research & Knowledge Specialist",
                    "role": "research_specialist",
                    "goal": f"Gather domain facts, structure, and key outline for: {task_desc}",
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_writer",
                    "name": "Content Writer Specialist",
                    "role": "writer_specialist",
                    "goal": f"Draft complete, polished text formatted into target file for: {task_desc}",
                    "depends_on": ["agent_research"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 3. Media Showcase with Dynamic Visual Assets
    is_media_showcase = any(k in t for k in ["image", "photo", "picture", "asset", "logo", "illustration"])
    if is_media_showcase:
        return (
            "software_fullstack",
            True,
            True,
            True,
            f"Media Showcase Multi-Agent Fleet: Asset Specialist downloads verified media, and Frontend Specialist constructs presentation for: {task_desc}",
            [
                {
                    "id": "agent_asset",
                    "name": "Asset & Media Specialist",
                    "role": "asset_specialist",
                    "goal": f"Gather and download high-resolution verified media assets for: {task_desc}",
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_frontend",
                    "name": "Dashboard UI Specialist",
                    "role": "frontend_specialist",
                    "goal": f"Construct responsive presentation page embedding verified media assets for: {task_desc}",
                    "depends_on": ["agent_asset"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 4. Full-Stack Live Stream / Motor Pricing Dashboard / Multi-Tier
    is_fullstack = any(
        k in t for k in [
            "dashboard", "live price", "ai agent who", "fetch", "motor", "telemetry",
            "frontend and backend", "fullstack", "full-stack", "price of", "stream",
        ]
    )
    if is_fullstack:
        return (
            "software_fullstack",
            True,
            True,
            True,
            f"Full-Stack Multi-Agent Fleet: Collaborating team for live application: {task_desc}",
            [
                {
                    "id": "agent_data",
                    "name": "Live Price & Data Specialist",
                    "role": "data_specialist",
                    "goal": f"Build data poller, API fetcher, or mock live pricing feed for: {task_desc}",
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_backend",
                    "name": "Backend API Specialist",
                    "role": "backend_specialist",
                    "goal": f"Create API service and logic for: {task_desc}",
                    "depends_on": ["agent_data"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_frontend",
                    "name": "Dashboard UI Specialist",
                    "role": "frontend_specialist",
                    "goal": f"Construct responsive live UI dashboard for: {task_desc}",
                    "depends_on": ["agent_backend"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 4. Standard Bugfix / Code Patch
    return (
        "bugfix",
        False,
        True,
        True,
        f"Targeted Code Implementation: Focus on direct resolution for: {task_desc}",
        [
            {
                "id": "agent_code",
                "name": "Code Implementation Specialist",
                "role": "code_specialist",
                "goal": task_desc,
                "depends_on": [],
                "status": "pending",
                "output": None,
                "artifacts": {},
            }
        ],
    )


def supervisor_node(state: CrewlineState) -> CrewlineState:
    """Supervisor node that analyzes task complexity and decomposes into sub-agents."""
    task_desc = state["task_description"]
    repo_path = state["repo_path"]
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")
    task_lower = task_desc.lower()

    logger.info(f"Supervisor Agent evaluating dynamic task decomposition for {state['task_id']}")

    # 1. Multi-File Repo Indexing & Codebase Intelligence
    # For pure content (e.g. cow essay in txt) or workspace wipes, skip unnecessary AST codebase indexing!
    is_pure_content = (
        bool(re.search(r"\b(essay|poem|story|article|blog|txt\b|markdown|readme|write\s+about)\b", task_lower))
        and not any(code_kw in task_lower for code_kw in ["pytest", "def ", "class ", "api", "endpoint", "flask", "fastapi"])
    )
    is_wipe = is_delete_all_request(task_desc) or is_delete_folder_request(task_desc)

    codebase_ctx: Dict[str, Any] = {}
    if not is_pure_content and not is_wipe:
        try:
            from app.tools.codebase_intelligence import CodebaseIntelligence
            intel = CodebaseIntelligence(repo_path)
            codebase_ctx = intel.get_task_relevant_context(task_desc)
            state["codebase_index"] = codebase_ctx

            # Record codebase indexing step in telemetry
            step_num = len(steps) + 1
            idx_timestamp = datetime.now(timezone.utc).isoformat()
            matched_names = codebase_ctx.get("matched_files", [])
            targets_str = ", ".join(matched_names) if matched_names else "whole repository"
            indexer_step = {
                "step_number": step_num,
                "node": "codebase_indexer",
                "status": "completed",
                "details": {
                    "total_files": codebase_ctx["total_files"],
                    "total_symbols": codebase_ctx["total_symbols"],
                    "identified_targets": matched_names,
                    "tree_preview": codebase_ctx["ascii_tree"][:300],
                    "message": f"Codebase Intelligence: Indexed {codebase_ctx['total_files']} files & {codebase_ctx['total_symbols']} symbols. Target files: {targets_str}",
                },
                "timestamp": idx_timestamp,
            }
            steps.append(indexer_step)
            if convex_run_id:
                convex_service.add_step(
                    run_id=convex_run_id,
                    step_number=step_num,
                    node_name="codebase_indexer",
                    status="completed",
                    details=indexer_step["details"],
                    timestamp=idx_timestamp,
                )
        except Exception as e:
            logger.warning(f"Could not build codebase intelligence in supervisor: {e}")

    # Refresh file context: prioritize targeted files if repository is large
    if codebase_ctx.get("target_files_content"):
        files_map = codebase_ctx["target_files_content"]
    else:
        files_map = get_repo_files(repo_path)
    state["file_context"] = files_map
    formatted_context = format_files_for_prompt(files_map)

    # 2. Dynamic Task Archetype & Sub-Agent Fleet Decomposition
    task_archetype, is_multi_agent, requires_testing, requires_review, plan_summary, subagents = detect_heuristic_archetype(task_desc)

    # If Gemini is configured and not in mock mode, ask Gemini for tailored decomposition
    if not settings.MOCK_LLM and settings.GEMINI_API_KEY:
        try:
            llm = get_llm_client(state.get("model_name") or settings.PLANNER_MODEL)
            tree_text = codebase_ctx.get("ascii_tree", "") if codebase_ctx else ""
            symbols_text = codebase_ctx.get("symbols_summary", "") if codebase_ctx else ""
            history_items = state.get("conversation_history", [])
            history_block = ""
            if history_items:
                history_block = "PRIOR CONVERSATION TURNS IN THIS WORKSPACE:\n"
                for item in history_items:
                    history_block += f"- Turn {item.get('turn')}: '{item.get('prompt')}' -> Result: {item.get('status')}\n"
                history_block += "\n"

            prompt = (
                f"{history_block}"
                f"CURRENT TASK OBJECTIVE:\n{task_desc}\n\n"
                f"REPOSITORY FILE TREE:\n{tree_text}\n\n"
                f"CODEBASE SYMBOLS (AST):\n{symbols_text}\n\n"
                f"RELEVANT CODE FILES:\n{formatted_context}\n\n"
                "Analyze task objective and return strict JSON decomposition matching the requested schema."
            )
            messages = [
                SystemMessage(content=SUPERVISOR_SYSTEM_PROMPT),
                HumanMessage(content=prompt),
            ]
            response = llm.invoke(messages)
            content = response.content if isinstance(response.content, str) else str(response.content)

            clean_json = content.strip()
            if clean_json.startswith("```"):
                clean_json = clean_json.split("\n", 1)[1]
                if clean_json.endswith("```"):
                    clean_json = clean_json.rsplit("```", 1)[0]
            clean_json = clean_json.strip()

            parsed = json.loads(clean_json)
            task_archetype = parsed.get("task_archetype", task_archetype)
            is_multi_agent = parsed.get("is_multi_agent", is_multi_agent)
            requires_testing = parsed.get("requires_testing", requires_testing)
            requires_review = parsed.get("requires_review", requires_review)
            plan_summary = parsed.get("plan_summary", plan_summary)
            raw_subagents = parsed.get("subagents", [])

            if raw_subagents:
                subagents = []
                for sa in raw_subagents:
                    subagents.append({
                        "id": sa.get("id", f"agent_{len(subagents)+1}"),
                        "name": sa.get("name", "Specialist Agent"),
                        "role": sa.get("role", "code_specialist"),
                        "goal": sa.get("goal", task_desc),
                        "depends_on": sa.get("depends_on", []),
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    })
        except Exception as e:
            logger.warning(f"Supervisor LLM decomposition fallback to heuristic: {e}")

    # Populate state
    state["plan"] = plan_summary
    state["task_archetype"] = task_archetype
    state["is_multi_agent"] = is_multi_agent
    state["requires_testing"] = requires_testing
    state["requires_review"] = requires_review
    state["subagents"] = subagents
    state["subagent_artifacts"] = {}

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()
    step_record = {
        "step_number": step_number,
        "node": "supervisor",
        "status": "completed",
        "details": {
            "task_archetype": task_archetype,
            "is_multi_agent": is_multi_agent,
            "requires_testing": requires_testing,
            "requires_review": requires_review,
            "subagents_count": len(subagents),
            "subagents": [
                {
                    "id": sa["id"],
                    "name": sa["name"],
                    "role": sa["role"],
                    "goal": sa["goal"],
                    "depends_on": sa["depends_on"],
                }
                for sa in subagents
            ],
            "plan_summary": plan_summary,
        },
        "timestamp": timestamp,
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
            timestamp=timestamp,
        )

    state["steps"] = steps
    return state
