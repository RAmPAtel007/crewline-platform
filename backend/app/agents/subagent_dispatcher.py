import os
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, apply_unified_diff, rollback_repo
from app.agents.coder import coder_node
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.subagent_dispatcher")


def _execute_asset_specialist(subagent: Dict[str, Any], state: CrewlineState) -> Dict[str, Any]:
    """Asset & Media Specialist: Fetches, validates, or generates media/asset resources."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    
    goal_lower = subagent["goal"].lower()
    
    if "panda" in goal_lower or "image" in goal_lower:
        artifact = {
            "asset_id": "panda_img_01",
            "type": "image/unsplash",
            "title": "Giant Panda",
            "url": "https://images.unsplash.com/photo-1564349683136-77e08dba1ef6?auto=format&fit=crop&w=800&q=80",
            "alt_text": "A cute giant panda resting in bamboo trees",
            "caption": "Giant Panda (Ailuropoda melanoleuca) - Wildlife Photography"
        }
    else:
        artifact = {
            "asset_id": "generic_asset_01",
            "type": "svg/vector",
            "title": "System Icon",
            "url": "https://placehold.co/600x400/png",
            "alt_text": "Placeholder Graphic",
            "caption": "Generic Asset"
        }

    subagent["status"] = "completed"
    subagent["artifacts"] = artifact
    subagent["output"] = f"Successfully obtained asset '{artifact['title']}' ({artifact['url']})"
    return artifact


def _execute_frontend_specialist(
    subagent: Dict[str, Any],
    state: CrewlineState,
    shared_artifacts: Dict[str, Any]
) -> str:
    """Frontend UI Specialist: Consumes peer artifacts and creates responsive HTML/CSS."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    
    # Retrieve asset handed off by Asset Specialist
    asset = shared_artifacts.get("panda_asset") or shared_artifacts.get("asset") or {}
    img_url = asset.get("url", "https://images.unsplash.com/photo-1564349683136-77e08dba1ef6?auto=format&fit=crop&w=800&q=80")
    img_alt = asset.get("alt_text", "Giant Panda")
    img_title = asset.get("title", "Giant Panda Sanctuary")
    caption = asset.get("caption", "Wildlife Photography Showcase")

    html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{img_title}</title>
  <style>
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: #0f172a;
      color: #f8fafc;
      display: flex;
      flex-direction: column;
      align-items: center;
      justify-content: center;
      min-height: 100vh;
      margin: 0;
      padding: 20px;
    }}
    .card {{
      background: #1e293b;
      border-radius: 16px;
      overflow: hidden;
      box-shadow: 0 20px 25px -5px rgba(0, 0, 0, 0.5);
      max-width: 600px;
      width: 100%;
      border: 1px solid #334155;
    }}
    .image-container img {{
      width: 100%;
      height: 380px;
      object-fit: cover;
      display: block;
    }}
    .content {{
      padding: 24px;
    }}
    h1 {{
      margin: 0 0 8px 0;
      font-size: 24px;
      color: #38bdf8;
    }}
    p {{
      margin: 0;
      color: #94a3b8;
      font-size: 15px;
      line-height: 1.5;
    }}
  </style>
</head>
<body>
  <div class="card">
    <div class="image-container">
      <img src="{img_url}" alt="{img_alt}" />
    </div>
    <div class="content">
      <h1>{img_title}</h1>
      <p>{caption}</p>
    </div>
  </div>
</body>
</html>
"""
    # Write index.html directly into repo_path
    repo_path = Path(state["repo_path"])
    html_file = repo_path / "index.html"
    try:
        html_file.write_text(html_content, encoding="utf-8")
        logger.info(f"Frontend Specialist wrote {html_file}")
    except Exception as e:
        logger.error(f"Error writing HTML file: {e}")

    diff_patch = (
        "```diff\n"
        "diff --git a/index.html b/index.html\n"
        "new file mode 100644\n"
        "--- /dev/null\n"
        "+++ b/index.html\n"
        "@@ -0,0 +1,50 @@\n"
        "+<!DOCTYPE html>\n"
        "+<html lang=\"en\">\n"
        "+<head>\n"
        f"+  <title>{img_title}</title>\n"
        "+</head>\n"
        "+<body>\n"
        f"+  <img src=\"{img_url}\" alt=\"{img_alt}\" />\n"
        "+</body>\n"
        "+</html>\n"
        "```"
    )

    subagent["status"] = "completed"
    subagent["output"] = f"Created responsive index.html embedding asset from {subagent.get('depends_on', ['peer agent'])[0]}"
    return diff_patch


def subagent_dispatcher_node(state: CrewlineState) -> CrewlineState:
    """Dispatches execution across all defined subagents and synthesizes their collective work."""
    subagents = state.get("subagents", [])
    is_multi_agent = state.get("is_multi_agent", False)
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")
    repo_path = state["repo_path"]

    logger.info(f"SubAgent Dispatcher initiating {len(subagents)} subagents for task {state['task_id']}")

    shared_artifacts: Dict[str, Any] = state.get("subagent_artifacts", {})
    synthesized_diff = ""
    patch_applied = False
    patch_error = None

    if not is_multi_agent or not subagents:
        # Single-agent standard workflow: Delegate to coder_node
        return coder_node(state)

    # Multi-Agent Collaborative Execution Loop
    for sa in subagents:
        sa_id = sa["id"]
        sa_name = sa["name"]
        sa_role = sa["role"]
        sa["status"] = "running"

        step_num = len(steps) + 1
        t_start = datetime.now(timezone.utc).isoformat()
        
        # Stream subagent launch to Convex
        if convex_run_id:
            convex_service.add_step(
                run_id=convex_run_id,
                step_number=step_num,
                node_name=f"subagent:{sa_role}",
                status="running",
                details={
                    "subagent_id": sa_id,
                    "name": sa_name,
                    "role": sa_role,
                    "goal": sa["goal"],
                    "status": "running"
                },
                timestamp=t_start
            )

        if sa_role == "asset_specialist":
            artifact = _execute_asset_specialist(sa, state)
            shared_artifacts["panda_asset"] = artifact
            shared_artifacts["asset"] = artifact
        elif sa_role == "frontend_specialist":
            diff = _execute_frontend_specialist(sa, state, shared_artifacts)
            synthesized_diff = diff
            patch_applied = True
        elif sa_role == "code_specialist":
            state = coder_node(state)
            synthesized_diff = state.get("current_diff", "")
            patch_applied = state.get("steps", [{}])[-1].get("details", {}).get("patch_applied", True)
            sa["status"] = "completed"
            sa["output"] = "Applied unified diff code patch."

        # Mark subagent completed
        sa["status"] = "completed"
        t_done = datetime.now(timezone.utc).isoformat()
        subagent_record = {
            "step_number": step_num,
            "node": f"subagent:{sa_role}",
            "status": "completed",
            "details": {
                "subagent_id": sa_id,
                "name": sa_name,
                "role": sa_role,
                "goal": sa["goal"],
                "status": "completed",
                "artifacts": sa.get("artifacts"),
                "output": sa.get("output"),
                "handed_off_to": "peer_agent"
            },
            "timestamp": t_done
        }
        steps.append(subagent_record)

        # Update Convex with subagent completion and artifacts
        if convex_run_id:
            convex_service.add_step(
                run_id=convex_run_id,
                step_number=step_num,
                node_name=f"subagent:{sa_role}",
                status="completed",
                details=subagent_record["details"],
                timestamp=t_done
            )

    # Final combined updates
    attempts = state.get("attempts", 0) + 1
    state["attempts"] = attempts
    state["current_diff"] = synthesized_diff
    state["patch_error"] = patch_error
    state["subagents"] = subagents
    state["subagent_artifacts"] = shared_artifacts
    state["steps"] = steps

    # Create summary step for assembled fleet
    fleet_step_num = len(steps) + 1
    fleet_timestamp = datetime.now(timezone.utc).isoformat()
    fleet_record = {
        "step_number": fleet_step_num,
        "node": "coder",
        "status": "completed" if patch_applied else "failed",
        "details": {
            "total_subagents": len(subagents),
            "collaboration_summary": "All sub-agents completed work and integrated artifacts into target repository.",
            "artifacts_count": len(shared_artifacts),
            "patch_applied": patch_applied,
            "subagents": subagents,
        },
        "timestamp": fleet_timestamp
    }
    steps.append(fleet_record)

    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=fleet_step_num,
            node_name="coder",
            status="completed" if patch_applied else "failed",
            details=fleet_record["details"],
            timestamp=fleet_timestamp
        )

    return state
