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
Your task is to analyze user objectives and decompose non-trivial software engineering tasks into specialized collaborative sub-agent teams.

DECOMPOSITION PRINCIPLES:
1. "is_multi_agent": true for ANY task that involves:
   - Creating or scaffolding a new project, template, or application (React, Vite, Next.js, Node, FastAPI).
   - Building multi-tier apps (Frontend UI + Backend API + Data services).
   - Multi-file features, architectural refactoring, or media showcases.
   - Writing extensive research, documentation, or content.

2. "is_multi_agent": false ONLY for:
   - Atomic, targeted single-file bugfixes (e.g. "Fix divide by zero in calc.py", "Fix typo on line 12").
   - Simple single-file script adjustments.

3. Available Specialist Roles:
   - "scaffold_specialist": Initializes directory structure, package.json/configs, index files, and framework boilerplate.
   - "component_specialist": Builds starter components, routes, and custom application code.
   - "frontend_specialist": Builds responsive web interfaces, dashboards, and client styling.
   - "backend_specialist": Builds REST API endpoints, routing, controllers, and services.
   - "data_specialist": Builds data collectors, polling engines, or database models.
   - "asset_specialist": Finds and downloads high-resolution verified media and assets.
   - "research_specialist": Gathers domain knowledge, outlines, and structural facts.
   - "writer_specialist": Formats and drafts comprehensive documents into target text/markdown files.
   - "code_specialist": Direct unified git diff generation for targeted code fixes.

Return valid JSON with:
{
  "task_archetype": "scaffold_project | software_fullstack | feature_engineering | content | bugfix | workspace_management",
  "is_multi_agent": boolean,
  "requires_testing": boolean,
  "requires_review": boolean,
  "plan_summary": "Clear, detailed breakdown of how specialists will collaborate to achieve the goal",
  "subagents": [
    {
      "id": "agent_role_unique",
      "name": "Human-readable Specialist Title",
      "role": "scaffold_specialist | component_specialist | data_specialist | backend_specialist | frontend_specialist | asset_specialist | research_specialist | writer_specialist | code_specialist",
      "goal": "Clear actionable instruction for what this sub-agent must produce",
      "depends_on": ["upstream_agent_id_if_any"]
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

    # 2. Scaffolding / Project Initialization (React, Vite, Next, FastAPI, boilerplate, etc.)
    is_scaffold = any(
        k in t for k in [
            "npm create", "create-react-app", "create react", "vite", "scaffold",
            "bootstrap project", "init project", "initialize project", "new project",
            "boilerplate", "setup react", "setup vite", "setup fastapi", "starter template",
            "react base", "base of react", "react app", "fastapi app"
        ]
    )
    if is_scaffold:
        return (
            "scaffold_project",
            True,
            True,
            True,
            f"Project Scaffolding Fleet: Scaffold project structure, build configs, and implement component base for: {task_desc}",
            [
                {
                    "id": "agent_scaffold",
                    "name": "Project Scaffolder Specialist",
                    "role": "scaffold_specialist",
                    "goal": f"Scaffold project structure, build configs, package.json, and boilerplate entry files for: {task_desc}",
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_components",
                    "name": "Component & App Specialist",
                    "role": "component_specialist",
                    "goal": f"Implement interactive components, styling, and application logic on top of the scaffold for: {task_desc}",
                    "depends_on": ["agent_scaffold"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 3. Content / Essay / Docs
    is_content = (
        bool(re.search(r"\b(essay|poem|story|article|blog|txt\b|markdown|readme|write\s+about|documentation|notes)\b", t))
        and not any(code_kw in t for code_kw in ["pytest", "def ", "class ", "api", "endpoint", "flask", "fastapi", "npm", "react", "html"])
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

    # 4. Media Showcase with Dynamic Visual Assets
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

    # 5. Full-Stack / Web Apps / Multi-Component Software
    words = re.findall(r"\w+", t)
    is_fullstack = any(
        k in t for k in [
            "dashboard", "live price", "ai agent who", "fetch", "motor", "telemetry",
            "frontend and backend", "fullstack", "full-stack", "price of", "stream",
            "web app", "webapp", "crud", "todo app", "weather app", "e-commerce", "ecommerce",
            "database and ui", "api and ui", "backend and frontend", "chat app", "calculator",
            "application", "portal", "system"
        ]
    ) or (
        # Broad feature request with > 8 words that isn't a simple single-file tweak
        len(words) >= 8 and any(v in t for v in ["build", "create", "make", "implement", "develop", "generate"])
        and not any(s in t for s in ["typo", "single line", "fix typo", "rename", "comment"])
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
                    "goal": f"Build data poller, API fetcher, models, or mock data feed for: {task_desc}",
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
                    "goal": f"Construct responsive UI dashboard and presentation layer for: {task_desc}",
                    "depends_on": ["agent_backend"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 6. Standard Targeted Bugfix / Code Patch (Single file / precise fix)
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
