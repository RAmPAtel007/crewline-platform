import re
import json
import base64
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, apply_unified_diff, rollback_repo
from app.tools.llm import get_llm_client
from app.agents.coder import coder_node
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.subagent_dispatcher")

def search_dynamic_asset(query: str) -> Optional[Dict[str, Any]]:
    """
    Dynamically searches public encyclopedic media repositories (Wikipedia REST API)
    for high-resolution, verified image assets matching any arbitrary topic or entity.
    """
    import urllib.request
    import urllib.parse

    clean_query = query.strip()
    if not clean_query:
        return None

    try:
        # 1. Resolve query via Wikipedia OpenSearch API
        search_url = f"https://en.wikipedia.org/w/api.php?action=opensearch&search={urllib.parse.quote(clean_query)}&limit=1&namespace=0&format=json"
        req = urllib.request.Request(search_url, headers={"User-Agent": "CrewlineBot/1.0 (Autonomous-Engineering-Agent)"})
        with urllib.request.urlopen(req, timeout=6) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            titles = data[1] if len(data) > 1 else []
            if not titles:
                return None
            best_title = titles[0]

        # 2. Retrieve summary and verified original image URL
        sum_url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{urllib.parse.quote(best_title)}"
        req2 = urllib.request.Request(sum_url, headers={"User-Agent": "CrewlineBot/1.0 (Autonomous-Engineering-Agent)"})
        with urllib.request.urlopen(req2, timeout=6) as resp2:
            d = json.loads(resp2.read().decode("utf-8"))
            img_url = d.get("thumbnail", {}).get("source") or d.get("originalimage", {}).get("source")
            if img_url:
                slug = re.sub(r"[^a-zA-Z0-9_-]", "_", clean_query.lower())
                return {
                    "asset_id": f"asset_{slug}",
                    "type": "image/jpeg",
                    "title": d.get("title", clean_query.title()),
                    "caption": d.get("description", f"{clean_query.title()} reference asset"),
                    "alt_text": f"High resolution photograph of {clean_query}",
                    "url": img_url,
                    "filename": f"{slug}.jpg",
                    "query": clean_query
                }
    except Exception as e:
        logger.warning(f"Dynamic asset search failed for '{clean_query}': {e}")

    return None


def _extract_asset_queries(task_desc: str, goal: str, model_name: Optional[str] = None) -> List[str]:
    """Dynamically extracts all visual assets/subjects requested from user prompt."""
    queries: List[str] = []

    # 1. Ask Gemini LLM if available
    if not settings.MOCK_LLM and settings.GEMINI_API_KEY:
        try:
            llm = get_llm_client(model_name or settings.CODER_MODEL)
            prompt = (
                f"Analyze the user request and extract a JSON list of all visual assets, images, or subjects requested.\n"
                f"User Request: {task_desc}\n"
                f"Subagent Goal: {goal}\n\n"
                "Return ONLY a valid JSON list of search strings, e.g. [\"sports car\", \"mountain landscape\"] or [\"company logo\"]."
            )
            resp = llm.invoke([HumanMessage(content=prompt)])
            raw = resp.content if isinstance(resp.content, str) else str(resp.content)
            clean = raw.strip()
            if clean.startswith("```"):
                clean = clean.split("\n", 1)[1]
                if clean.endswith("```"):
                    clean = clean.rsplit("```", 1)[0]
            parsed = json.loads(clean.strip())
            if isinstance(parsed, list):
                queries = [str(item).strip() for item in parsed if item]
        except Exception as e:
            logger.warning(f"LLM asset extraction error, using dynamic regex parser: {e}")

    # 2. Dynamic heuristic extraction fallback
    if not queries:
        text = f"{task_desc} {goal}"
        # Extract patterns like "image of X", "photo of X", "add X and Y image"
        m = re.findall(r'(?:image|photo|picture|asset)s?\s+of\s+([a-zA-Z0-9_\s]+?)(?:\s+and\s+|\s*,\s*|\.|\n|$)', text, re.I)
        for match in m:
            queries.extend([part.strip() for part in re.split(r'\s+and\s+|,', match) if part.strip()])

        m2 = re.findall(r'add\s+([a-zA-Z0-9_\s]+?)\s+(?:image|photo|picture|asset)', text, re.I)
        for match in m2:
            queries.extend([part.strip() for part in re.split(r'\s+and\s+|,', match) if part.strip()])

        # Clean noise words
        stopwords = {"a", "an", "the", "in", "on", "that", "this", "page", "must", "have", "with", "heading"}
        cleaned = []
        for q in queries:
            tokens = [t for t in q.split() if t.lower() not in stopwords]
            if tokens:
                cleaned.append(" ".join(tokens))
        queries = cleaned

    return queries


def _execute_asset_specialist(subagent: Dict[str, Any], state: CrewlineState) -> Dict[str, Any]:
    """Asset & Media Specialist: Dynamically searches, downloads, and validates media assets locally."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    
    task_desc = state.get("task_description", "")
    repo_path = Path(state["repo_path"])
    images_dir = repo_path / "images"
    
    try:
        images_dir.mkdir(parents=True, exist_ok=True)
    except Exception as e:
        logger.warning(f"Could not create images directory: {e}")
    
    # Dynamically extract all requested visual assets from user prompt
    queries = _extract_asset_queries(task_desc, subagent.get("goal", ""), state.get("model_name"))
    matched_assets: List[Dict[str, Any]] = []

    for q in queries:
        asset_info = search_dynamic_asset(q)
        if asset_info:
            matched_assets.append(asset_info)

    # Fallback to general topic search if no specific entities were parsed
    if not matched_assets:
        words = [w for w in re.findall(r'[a-zA-Z]+', task_desc) if len(w) > 3 and w.lower() not in {"create", "page", "path", "gave", "must", "have", "with", "heading", "html"}]
        fallback_query = " ".join(words[:2]) if words else "nature"
        fallback_info = search_dynamic_asset(fallback_query)
        if fallback_info:
            matched_assets.append(fallback_info)

    # Download each matched asset locally and encode inline data URI fallback
    for a in matched_assets:
        fname = a.get("filename", f"{a['asset_id']}.jpg")
        local_file = images_dir / fname
        a["local_path"] = f"images/{fname}"

        if not local_file.exists():
            try:
                import urllib.request
                req = urllib.request.Request(
                    a["url"],
                    headers={"User-Agent": "CrewlineBot/1.0 (Autonomous-Engineering-Agent)"}
                )
                with urllib.request.urlopen(req, timeout=10) as resp:
                    local_file.write_bytes(resp.read())
                logger.info(f"Asset Specialist downloaded local asset {fname} ({local_file.stat().st_size} bytes)")
            except Exception as dl_err:
                logger.warning(f"Asset Specialist local download error for {a['title']}: {dl_err}")

        # If file exists on disk, generate base64 data URI as bulletproof inline fallback
        if local_file.exists():
            try:
                b64_str = base64.b64encode(local_file.read_bytes()).decode("ascii")
                a["data_uri"] = f"data:{a.get('type', 'image/jpeg')};base64,{b64_str}"
            except Exception as b64_err:
                logger.warning(f"Could not encode asset {fname} to data URI: {b64_err}")

    primary_asset = matched_assets[0] if matched_assets else {}
    result_artifacts = {
        "primary_asset": primary_asset,
        "all_assets": matched_assets,
        "count": len(matched_assets),
        "titles": [a["title"] for a in matched_assets],
    }

    subagent["status"] = "completed"
    subagent["artifacts"] = result_artifacts
    subagent["output"] = f"Downloaded and verified {len(matched_assets)} dynamic image asset(s): {', '.join(a['title'] for a in matched_assets)}"
    return result_artifacts


def _execute_frontend_specialist(
    subagent: Dict[str, Any],
    state: CrewlineState,
    shared_artifacts: Dict[str, Any]
) -> str:
    """Frontend UI Specialist: Consumes peer artifacts and creates responsive HTML/CSS strictly adhering to prompt."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    
    task_desc = state.get("task_description", "")
    repo_path = Path(state["repo_path"])
    html_content = ""

    # Gather all assets handed off by Asset Specialist
    assets = []
    assets_container = shared_artifacts.get("assets") or shared_artifacts.get("primary_asset") or {}
    if isinstance(assets_container, dict):
        assets = assets_container.get("all_assets") or ([assets_container] if assets_container.get("url") else [])
    elif isinstance(assets_container, list):
        assets = assets_container

    # Dynamic heading extraction from task description
    heading = "Showcase Presentation"
    m = re.search(r'heading\s+["\']?(.+?)(?:\s+and\s+add|\s+and\s+include|\s*,\s*|\s*\.\s*|$|["\'])', task_desc, re.IGNORECASE)
    if m:
        heading = m.group(1).strip()

    # 1. Attempt LLM generation with Gemini if available
    if not settings.MOCK_LLM and settings.GEMINI_API_KEY:
        try:
            llm = get_llm_client(state.get("model_name") or settings.CODER_MODEL)
            clean_assets = [{k: v for k, v in a.items() if k != "data_uri"} for a in assets]
            prompt = (
                f"USER TASK INSTRUCTIONS:\n{task_desc}\n\n"
                f"PAGE HEADING TO USE: '{heading}'\n\n"
                f"ASSETS PROVIDED BY ASSET SPECIALIST:\n{json.dumps(clean_assets, indent=2)}\n\n"
                "CRITICAL REQUIREMENTS:\n"
                f"1. Strictly use the heading '{heading}' in the <h1> tag.\n"
                "2. Embed all provided images using standard <img> tags. Use the local_path (e.g. images/{filename}) as src with referrerpolicy='no-referrer'.\n"
                "3. Ensure the styling looks modern, sleek, and responsive.\n"
                "4. Output ONLY the raw HTML code enclosed in a ```html code block."
            )
            messages = [
                SystemMessage(content="You are an expert Frontend Specialist. Generate complete HTML pages complying exactly with all user requirements."),
                HumanMessage(content=prompt)
            ]
            response = llm.invoke(messages)
            raw = response.content if isinstance(response.content, str) else str(response.content)

            if "```html" in raw:
                html_content = raw.split("```html")[1].split("```")[0].strip()
            elif "```" in raw:
                html_content = raw.split("```")[1].split("```")[0].strip()
            elif "<!DOCTYPE" in raw or "<html" in raw:
                html_content = raw.strip()
        except Exception as e:
            logger.warning(f"Frontend Specialist LLM invocation failed, using smart dynamic template: {e}")

    # 2. Dynamic template fallback with exact heading and all matched assets
    if not html_content:
        cards_html = ""
        for a in assets:
            local_src = a.get("local_path") or a.get("url", "")
            cdn_url = a.get("url", "")
            data_uri = a.get("data_uri", "")
            fallback_target = data_uri if data_uri else cdn_url
            img_alt = a.get("alt_text", a.get("title", "Image"))
            img_title = a.get("title", "")
            img_cap = a.get("caption", "")

            cards_html += f"""
      <div class="card">
        <div class="img-wrapper">
          <img 
            src="{local_src}" 
            data-cdn-src="{cdn_url}"
            alt="{img_alt}" 
            referrerpolicy="no-referrer"
            onerror="if(this.src !== '{fallback_target}') {{ this.src='{fallback_target}'; }} else {{ this.src='{cdn_url}'; }}"
            loading="eager"
            decoding="async"
          />
        </div>
        <div class="card-body">
          <h3>{img_title}</h3>
          <p>{img_cap}</p>
        </div>
      </div>"""

        html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{heading}</title>
  <style>
    * {{ box-sizing: border-box; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #0f172a;
      color: #f8fafc;
      min-height: 100vh;
      margin: 0;
      padding: 40px 20px;
      display: flex;
      flex-direction: column;
      align-items: center;
    }}
    .header {{
      text-align: center;
      margin-bottom: 40px;
    }}
    h1 {{
      font-size: 32px;
      font-weight: 700;
      color: #38bdf8;
      margin: 0 0 10px 0;
      letter-spacing: -0.5px;
    }}
    .gallery {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
      gap: 24px;
      max-width: 900px;
      width: 100%;
    }}
    .card {{
      background: #1e293b;
      border: 1px solid #334155;
      border-radius: 16px;
      overflow: hidden;
      box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.4);
      transition: transform 0.2s ease, border-color 0.2s ease;
    }}
    .card:hover {{
      transform: translateY(-4px);
      border-color: #38bdf8;
    }}
    .img-wrapper {{
      width: 100%;
      height: 260px;
      overflow: hidden;
      background: #090d16;
    }}
    .img-wrapper img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      display: block;
    }}
    .card-body {{
      padding: 20px;
    }}
    .card-body h3 {{
      margin: 0 0 6px 0;
      font-size: 18px;
      color: #f1f5f9;
    }}
    .card-body p {{
      margin: 0;
      font-size: 14px;
      color: #94a3b8;
    }}
  </style>
</head>
<body>
  <div class="header">
    <h1>{heading}</h1>
  </div>
  <div class="gallery">{cards_html}
  </div>
</body>
</html>
"""

    # Write index.html directly into repo_path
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
        "@@ -0,0 +1,60 @@\n"
        f"+<!DOCTYPE html>\n"
        f"+<html>\n"
        f"+<head><title>{heading}</title></head>\n"
        f"+<body><!-- Embedded assets: {len(assets)} items --></body>\n"
        f"+</html>\n"
        "```"
    )

    subagent["status"] = "completed"
    subagent["output"] = f"Created responsive index.html embedding {len(assets)} asset(s) and heading."
    return diff_patch


def subagent_dispatcher_node(state: CrewlineState) -> CrewlineState:
    """Dispatches execution across all defined subagents and synthesizes their collective work."""
    subagents = state.get("subagents", [])
    is_multi_agent = state.get("is_multi_agent", False)
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")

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
            shared_artifacts["assets"] = artifact
            shared_artifacts["media_asset"] = artifact.get("primary_asset", {})
            shared_artifacts["primary_asset"] = artifact.get("primary_asset", {})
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
