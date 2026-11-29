import re
import json
import logging
from datetime import datetime, timezone
from typing import Dict, Any, List, Tuple
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, format_files_for_prompt
from app.tools.approval_evaluator import (
    is_delete_all_request,
    is_delete_folder_request,
    extract_folder_name_from_task,
    is_composite_wipe_and_create,
)
from app.tools.llm import get_llm_client
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.supervisor")

SUPERVISOR_SYSTEM_PROMPT = """You are the Lead Autonomous Supervisor and Engineering Director inside the Crewline platform.
Your task is to analyze user objectives and decompose non-trivial software engineering tasks into specialized collaborative sub-agent teams organized into hierarchical, multi-depth dynamic feature streams.

DECOMPOSITION PRINCIPLES:
0. MINIMAL PLAN (most important). Plan only the work the user asked for. Every sub-agent writes files,
   so extra agents create unwanted files. Never add a scaffold, backend API, data service, images,
   README or tests that the user did not ask for. An empty repository is not a reason to scaffold.

1. "is_multi_agent": false (a single "code_specialist") for:
   - Bug fixes, small features and edits to existing files.
   - Creating a single file or page (e.g. "add an html page", "create a contact form", "write utils.py").
   - Any request that a single developer would finish in one sitting without splitting the work.

2. "is_multi_agent": true ONLY when the user explicitly asks for several distinct parts, e.g.
   "a FastAPI backend and a React frontend", or "attendance + payroll + chat + admin". Then use one
   sub-agent per requested part, and no more.

2b. Use "scaffold_specialist" ONLY when the user explicitly asks for a new framework project
    ("create a new React/Vite/Next.js/FastAPI app", "scaffold", "boilerplate"). Use "asset_specialist" ONLY
    when the user asks for images/photos/media. Use "research_specialist"/"writer_specialist" ONLY for
    essays, documents or written content.

3. Available Specialist Roles:
   - "scaffold_specialist": Initializes directory structure, package.json/configs, index files, and framework boilerplate.
   - "component_specialist": Builds starter components, routes, and custom application code.
   - "frontend_specialist": Builds responsive web interfaces, dashboards, and client styling.
   - "backend_specialist": Builds REST API endpoints, routing, controllers, and services.
   - "data_specialist": Builds data collectors, polling engines, GPS algorithms, or database models.
   - "asset_specialist": Finds and downloads high-resolution verified media and assets.
   - "research_specialist": Gathers domain knowledge, outlines, and structural facts.
   - "writer_specialist": Formats and drafts comprehensive documents into target text/markdown files.
   - "code_specialist": Direct unified git diff generation for targeted code fixes.

4. HIERARCHICAL MULTI-DEPTH DYNAMIC TASK STREAMS:
   - Decompose composite requests into parallel "task_streams" (feature columns).
   - Each stream runs as an independent track with its own logical depth:
     * Depth 1: Entry / foundation / data / research / scaffold.
     * Depth 2: Intermediary logic / controllers / processing / draft.
     * Depth 3: Polished integration / screen / check-in / presentation.
   - Streams can have varying depths based on their specific complexity.
   - All streams execute independently and will converge at a Fleet Convergence Join Node for unified verification.

Return valid JSON with:
{
  "task_archetype": "scaffold_project | software_fullstack | feature_engineering | content | bugfix | workspace_management",
  "is_multi_agent": boolean,
  "requires_testing": boolean,
  "requires_review": boolean,
  "plan_summary": "Clear, detailed breakdown of how specialist streams will collaborate to achieve the goal",
  "task_streams": [
    {
      "stream_id": "stream_unique_id",
      "stream_title": "Human-readable Stream / Feature Title",
      "nodes": [
        {
          "id": "agent_unique_id",
          "name": "Human-readable Specialist Title",
          "role": "scaffold_specialist | component_specialist | data_specialist | backend_specialist | frontend_specialist | asset_specialist | research_specialist | writer_specialist | code_specialist",
          "goal": "Clear actionable instruction for what this sub-agent must produce",
          "depth": 1,
          "depends_on": []
        }
      ]
    }
  ],
  "subagents": [
    {
      "id": "agent_role_unique",
      "name": "Human-readable Specialist Title",
      "role": "scaffold_specialist | component_specialist | data_specialist | backend_specialist | frontend_specialist | asset_specialist | research_specialist | writer_specialist | code_specialist",
      "goal": "Clear actionable instruction for what this sub-agent must produce",
      "stream_id": "stream_unique_id",
      "stream_title": "Human-readable Stream / Feature Title",
      "depth": 1,
      "depends_on": ["upstream_agent_id_if_any"]
    }
  ]
}
"""


def build_task_streams_from_subagents(subagents: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Groups subagents into ordered task streams by stream_id if defined, or constructs default streams."""
    streams_map: Dict[str, Dict[str, Any]] = {}
    default_stream_nodes: List[Dict[str, Any]] = []

    for sa in subagents:
        stream_id = sa.get("stream_id")
        if stream_id:
            if stream_id not in streams_map:
                streams_map[stream_id] = {
                    "stream_id": stream_id,
                    "stream_title": sa.get("stream_title") or stream_id.replace("stream_", "").replace("_", " ").title(),
                    "nodes": []
                }
            streams_map[stream_id]["nodes"].append(sa)
        else:
            default_stream_nodes.append(sa)

    if streams_map:
        res = list(streams_map.values())
        if default_stream_nodes:
            res.append({
                "stream_id": "stream_core",
                "stream_title": "Core Execution Track",
                "nodes": default_stream_nodes
            })
        return res

    # If no stream_ids were specified, group into a single stream with sequential depths
    if default_stream_nodes:
        for idx, sa in enumerate(default_stream_nodes):
            sa["depth"] = idx + 1
        return [{
            "stream_id": "stream_main",
            "stream_title": "Main Pipeline Stream",
            "nodes": default_stream_nodes
        }]

    return []


def detect_heuristic_archetype(task_desc: str) -> Tuple[str, bool, bool, bool, str, List[Dict[str, Any]]]:
    """
    Fallback deterministic heuristic when LLM is unavailable or for instant classification.
    Returns: (task_archetype, is_multi_agent, requires_testing, requires_review, plan_summary, subagents)
    """
    t = task_desc.lower()

    # 1. Composite Multi-Depth Dynamic Streams: Attendance + Payroll + Chat + Admin
    is_attendance = bool(re.search(r"\b(attendence|attendance|geofenc|geofencing)\b", t))
    is_payroll = bool(re.search(r"\b(pay\s*roll|payroll)\b", t))
    is_chat = bool(re.search(r"\b(chat|messaging|communication)\b", t))
    is_admin = bool(re.search(r"\b(admin|admin@gmail\.com|rbac)\b", t))

    if (is_attendance and (is_payroll or is_chat or is_admin)) or (sum([is_attendance, is_payroll, is_chat, is_admin]) >= 2):
        plan_msg = (
            "Hierarchical Multi-Depth Feature DAG: Parallel independent streams for Attendance (GPS geofencing & camera), "
            "HR Payroll management, office chat system, and Admin RBAC access control."
        )
        return (
            "feature_engineering",
            True,
            True,
            True,
            plan_msg,
            [
                # Stream 1: Attendance & Geofencing (Depth 1 -> 2 -> 3)
                {
                    "id": "agent_attendance_geo",
                    "name": "GPS Geofencing Specialist",
                    "role": "data_specialist",
                    "goal": "Implement GPS coordinates validator & Haversine formula calculation ensuring user is within 1km radius.",
                    "stream_id": "stream_attendance",
                    "stream_title": "Attendance & Geofencing Track",
                    "depth": 1,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_attendance_cam",
                    "name": "Camera & Snapshot Specialist",
                    "role": "frontend_specialist",
                    "goal": "Build webcam video feed, user photo snapshot capture, and verification preview.",
                    "stream_id": "stream_attendance",
                    "stream_title": "Attendance & Geofencing Track",
                    "depth": 2,
                    "depends_on": ["agent_attendance_geo"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_attendance_ui",
                    "name": "Attendance Check-In Specialist",
                    "role": "component_specialist",
                    "goal": "Wire attendance button, screen navigation, geofence check, and final check-in submission.",
                    "stream_id": "stream_attendance",
                    "stream_title": "Attendance & Geofencing Track",
                    "depth": 3,
                    "depends_on": ["agent_attendance_cam"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                # Stream 2: HR Payroll Portal (Depth 1 -> 2)
                {
                    "id": "agent_payroll_schema",
                    "name": "Payroll Data Specialist",
                    "role": "data_specialist",
                    "goal": "Build payroll data schema, compensation records, and HR mutation endpoints.",
                    "stream_id": "stream_payroll",
                    "stream_title": "HR Payroll Management Track",
                    "depth": 1,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_payroll_ui",
                    "name": "HR Payroll UI Specialist",
                    "role": "frontend_specialist",
                    "goal": "Build HR payroll dashboard button, editable salary table, and salary adjustment controls.",
                    "stream_id": "stream_payroll",
                    "stream_title": "HR Payroll Management Track",
                    "depth": 2,
                    "depends_on": ["agent_payroll_schema"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                # Stream 3: Office Chat System (Depth 1 -> 2)
                {
                    "id": "agent_chat_service",
                    "name": "Realtime Messaging Specialist",
                    "role": "backend_specialist",
                    "goal": "Implement office messaging broker, conversation persistence, and user communication routes.",
                    "stream_id": "stream_chat",
                    "stream_title": "Office Communication Track",
                    "depth": 1,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_chat_ui",
                    "name": "Chat Room UI Specialist",
                    "role": "frontend_specialist",
                    "goal": "Build responsive office chat drawer, messaging feed, and employee list.",
                    "stream_id": "stream_chat",
                    "stream_title": "Office Communication Track",
                    "depth": 2,
                    "depends_on": ["agent_chat_service"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                # Stream 4: Admin RBAC & User Management (Depth 1 -> 2)
                {
                    "id": "agent_admin_auth",
                    "name": "Admin RBAC Security Specialist",
                    "role": "backend_specialist",
                    "goal": "Enforce authentication check restricting user addition and removal strictly to admin@gmail.com.",
                    "stream_id": "stream_admin",
                    "stream_title": "Admin RBAC Management Track",
                    "depth": 1,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_admin_mgmt",
                    "name": "Admin Console Specialist",
                    "role": "component_specialist",
                    "goal": "Build admin dashboard modal/panel allowing admin@gmail.com to add and remove users.",
                    "stream_id": "stream_admin",
                    "stream_title": "Admin RBAC Management Track",
                    "depth": 2,
                    "depends_on": ["agent_admin_auth"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 2. Composite Multi-Depth Dynamic Streams: Wipe + Creation (e.g. Wonders of the World + HTML + Calculator, Animals + React, Scaffolding, etc.)
    if is_composite_wipe_and_create(task_desc):
        # Case A: Wonders of the World + HTML + CSS + Calculator Showcase
        is_wonders_showcase = any(k in t for k in ["wonder", "wonders", "world", "monument", "pyramid", "taj mahal", "colosseum"])
        is_calculator_req = any(k in t for k in ["calculator", "calc", "arithmetic", "math"])
        is_html_req = any(k in t for k in ["html", "css", "web page", "webpage", "website", "page"])

        if is_wonders_showcase or (is_html_req and is_calculator_req):
            plan_msg = (
                "Hierarchical Multi-Depth DAG: Independent parallel tracks for Workspace Management (approval gated), "
                "Top 8 Wonders of the World Research & Visual Assets, Responsive Presentation UI, and Integrated Interactive Calculator."
            )
            return (
                "feature_engineering",
                True,
                False,  # Client-side HTML/JS showcase does not require pytest sandbox
                True,
                plan_msg,
                [
                    # Stream 1: Workspace Management Track (Depth 1)
                    {
                        "id": "agent_workspace",
                        "name": "Workspace Cleanup Specialist",
                        "role": "code_specialist",
                        "goal": "Clean and wipe all files from target workspace upon human confirmation.",
                        "stream_id": "stream_workspace",
                        "stream_title": "Workspace Management Track",
                        "depth": 1,
                        "depends_on": [],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    # Stream 2: Wonders Knowledge & Assets Track (Depth 1 -> 2)
                    {
                        "id": "agent_wonders_research",
                        "name": "Wonders Research Specialist",
                        "role": "research_specialist",
                        "goal": "Gather historical facts, locations, and descriptions for the Top 8 Wonders of the World.",
                        "stream_id": "stream_wonders",
                        "stream_title": "Wonders Knowledge Track",
                        "depth": 1,
                        "depends_on": [],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    {
                        "id": "agent_wonders_assets",
                        "name": "Asset & Media Specialist",
                        "role": "asset_specialist",
                        "goal": "Acquire and verify high-resolution photographic media for each of the Top 8 Wonders.",
                        "stream_id": "stream_wonders",
                        "stream_title": "Wonders Knowledge Track",
                        "depth": 2,
                        "depends_on": ["agent_wonders_research"],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    # Stream 3: Responsive Presentation & UI Track (Depth 2)
                    {
                        "id": "agent_wonders_ui",
                        "name": "Frontend UI Specialist",
                        "role": "frontend_specialist",
                        "goal": "Construct modern responsive HTML with sleek CSS grid cards and typography showcasing the Top 8 Wonders.",
                        "stream_id": "stream_presentation",
                        "stream_title": "Showcase Presentation Track",
                        "depth": 2,
                        "depends_on": ["agent_wonders_research", "agent_wonders_assets"],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    # Stream 4: Interactive Calculator Component Track (Depth 2)
                    {
                        "id": "agent_calculator",
                        "name": "Calculator Component Specialist",
                        "role": "component_specialist",
                        "goal": "Implement interactive arithmetic and standard calculator positioned directly beneath the Wonders section.",
                        "stream_id": "stream_calculator",
                        "stream_title": "Interactive Tools Track",
                        "depth": 2,
                        "depends_on": ["agent_wonders_ui"],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                ],
            )

        # Case B: Wildlife Knowledge Dossier + React Application
        has_animal_kw = bool(re.search(r"\b(lion|tiger|owl|animal|essay|txt|text\s+file)\b", t))
        has_react_kw = any(k in t for k in ["react", "school", "dashboard and nav", "navbar", "vite", "scaffold"])

        if has_animal_kw or has_react_kw:
            plan_msg = (
                "Hierarchical Multi-Depth DAG: Independent parallel tracks for Workspace Management (approval gated), "
                "Animal Research dossier, and React Application development."
            )
            return (
                "feature_engineering",
                True,
                True,
                True,
                plan_msg,
                [
                    # Stream 1: Workspace Management (Depth 1)
                    {
                        "id": "agent_workspace",
                        "name": "Workspace Cleanup Specialist",
                        "role": "code_specialist",
                        "goal": "Clean and wipe all files from target workspace upon human confirmation.",
                        "stream_id": "stream_workspace",
                        "stream_title": "Workspace Management Track",
                        "depth": 1,
                        "depends_on": [],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    # Stream 2: Animal Knowledge (Depth 1 -> 2)
                    {
                        "id": "agent_animal_research",
                        "name": "Wildlife Research Specialist",
                        "role": "research_specialist",
                        "goal": "Gather comprehensive facts and traits for lion, tiger, and owl.",
                        "stream_id": "stream_animals",
                        "stream_title": "Wildlife Knowledge Track",
                        "depth": 1,
                        "depends_on": [],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    {
                        "id": "agent_animal_writer",
                        "name": "Wildlife Content Specialist",
                        "role": "writer_specialist",
                        "goal": "Compile and draft animal dossier into target text file.",
                        "stream_id": "stream_animals",
                        "stream_title": "Wildlife Knowledge Track",
                        "depth": 2,
                        "depends_on": ["agent_animal_research"],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    # Stream 3: React School Portal (Depth 1 -> 2)
                    {
                        "id": "agent_react_scaffold",
                        "name": "Project Scaffolder Specialist",
                        "role": "scaffold_specialist",
                        "goal": "Scaffold React project boilerplate, configurations, and core dependencies.",
                        "stream_id": "stream_react_school",
                        "stream_title": "React Application Track",
                        "depth": 1,
                        "depends_on": [],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                    {
                        "id": "agent_school_dashboard",
                        "name": "School Dashboard & Nav Specialist",
                        "role": "component_specialist",
                        "goal": "Construct navigation bar and responsive school directory dashboard.",
                        "stream_id": "stream_react_school",
                        "stream_title": "React Application Track",
                        "depth": 2,
                        "depends_on": ["agent_react_scaffold"],
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    },
                ],
            )

        # Case C: General Composite Wipe + Project Scaffolding
        plan_msg = (
            "Hierarchical Multi-Depth DAG: Independent parallel tracks for Workspace Management (approval gated), "
            f"Project Architecture, and Feature Implementation for: {task_desc}"
        )
        return (
            "scaffold_project",
            True,
            True,
            True,
            plan_msg,
            [
                {
                    "id": "agent_workspace",
                    "name": "Workspace Cleanup Specialist",
                    "role": "code_specialist",
                    "goal": "Clean and wipe all files from target workspace upon human confirmation.",
                    "stream_id": "stream_workspace",
                    "stream_title": "Workspace Track",
                    "depth": 1,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_scaffold",
                    "name": "Project Scaffolder Specialist",
                    "role": "scaffold_specialist",
                    "goal": f"Scaffold project structure, entry points, and configs for: {task_desc}",
                    "stream_id": "stream_scaffold",
                    "stream_title": "Scaffolding Track",
                    "depth": 1,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
                {
                    "id": "agent_components",
                    "name": "Component & App Specialist",
                    "role": "component_specialist",
                    "goal": f"Implement interactive components, application logic, and styling for: {task_desc}",
                    "stream_id": "stream_scaffold",
                    "stream_title": "Scaffolding Track",
                    "depth": 2,
                    "depends_on": ["agent_scaffold"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 3. Workspace / Wipe / Folder Deletion (Single task)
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
                    "stream_id": "stream_workspace",
                    "stream_title": "Workspace Track",
                    "depth": 1,
                    "depends_on": [],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                }
            ],
        )

    # 4. Scaffolding / Project Initialization (React, Vite, Next, FastAPI, boilerplate, etc.)
    from app.tools.project_scaffolder import wants_new_project_scaffold
    is_scaffold = wants_new_project_scaffold(task_desc)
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
                    "stream_id": "stream_scaffold",
                    "stream_title": "Scaffolding Track",
                    "depth": 1,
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
                    "stream_id": "stream_scaffold",
                    "stream_title": "Scaffolding Track",
                    "depth": 2,
                    "depends_on": ["agent_scaffold"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 5. Content / Essay / Docs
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
                    "stream_id": "stream_content",
                    "stream_title": "Content Track",
                    "depth": 1,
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
                    "stream_id": "stream_content",
                    "stream_title": "Content Track",
                    "depth": 2,
                    "depends_on": ["agent_research"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 6. Media Showcase with Dynamic Visual Assets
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
                    "stream_id": "stream_assets",
                    "stream_title": "Media Assets Track",
                    "depth": 1,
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
                    "stream_id": "stream_frontend",
                    "stream_title": "UI Presentation Track",
                    "depth": 1,
                    "depends_on": ["agent_asset"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 7. Full-Stack / Web Apps / Multi-Component Software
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
                    "stream_id": "stream_backend",
                    "stream_title": "Data & API Track",
                    "depth": 1,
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
                    "stream_id": "stream_backend",
                    "stream_title": "Data & API Track",
                    "depth": 2,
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
                    "stream_id": "stream_frontend",
                    "stream_title": "UI Dashboard Track",
                    "depth": 1,
                    "depends_on": ["agent_backend"],
                    "status": "pending",
                    "output": None,
                    "artifacts": {},
                },
            ],
        )

    # 8. Standard Targeted Bugfix / Code Patch (Single file / precise fix)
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
                "stream_id": "stream_code",
                "stream_title": "Code Patch Track",
                "depth": 1,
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
            raw_task_streams = parsed.get("task_streams", [])
            raw_subagents = parsed.get("subagents", [])

            if raw_task_streams:
                subagents = []
                for s_idx, st in enumerate(raw_task_streams):
                    s_id = st.get("stream_id") or f"stream_{s_idx+1}"
                    s_title = st.get("stream_title") or f"Stream {s_idx+1}"
                    for n_idx, sa in enumerate(st.get("nodes", [])):
                        depth = sa.get("depth", n_idx + 1)
                        subagents.append({
                            "id": sa.get("id", f"agent_{s_id}_{n_idx+1}"),
                            "name": sa.get("name", "Specialist Agent"),
                            "role": sa.get("role", "code_specialist"),
                            "goal": sa.get("goal", task_desc),
                            "stream_id": s_id,
                            "stream_title": s_title,
                            "depth": depth,
                            "depends_on": sa.get("depends_on", []),
                            "status": "pending",
                            "output": None,
                            "artifacts": {},
                        })
            elif raw_subagents:
                subagents = []
                for sa in raw_subagents:
                    subagents.append({
                        "id": sa.get("id", f"agent_{len(subagents)+1}"),
                        "name": sa.get("name", "Specialist Agent"),
                        "role": sa.get("role", "code_specialist"),
                        "goal": sa.get("goal", task_desc),
                        "stream_id": sa.get("stream_id"),
                        "stream_title": sa.get("stream_title"),
                        "depth": sa.get("depth", 1),
                        "depends_on": sa.get("depends_on", []),
                        "status": "pending",
                        "output": None,
                        "artifacts": {},
                    })
        except Exception as e:
            logger.warning(f"Supervisor LLM decomposition fallback to heuristic: {e}")

    # Build hierarchical task streams
    task_streams = build_task_streams_from_subagents(subagents)

    # Populate state
    state["plan"] = plan_summary
    state["task_archetype"] = task_archetype
    state["is_multi_agent"] = is_multi_agent
    state["requires_testing"] = requires_testing
    state["requires_review"] = requires_review
    state["subagents"] = subagents
    state["task_streams"] = task_streams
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
            "task_streams": task_streams,
            "subagents": [
                {
                    "id": sa["id"],
                    "name": sa["name"],
                    "role": sa["role"],
                    "goal": sa["goal"],
                    "stream_id": sa.get("stream_id"),
                    "stream_title": sa.get("stream_title"),
                    "depth": sa.get("depth", 1),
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
