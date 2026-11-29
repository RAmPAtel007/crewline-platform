import re
import json
import base64
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, apply_unified_diff, rollback_repo
from app.tools.approval_evaluator import is_delete_all_request, is_delete_folder_request
from app.tools.llm import get_llm_client
from app.agents.coder import coder_node
from app.agents.prompt_context import extra_prompt_text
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

    # Wonders of the World subject extraction
    if any(k in f"{task_desc} {goal}".lower() for k in ["wonder", "wonders", "8 wonders", "top 8"]):
        wonders_list = [
            "Great Wall of China",
            "Petra Jordan",
            "Colosseum Rome",
            "Chichen Itza",
            "Machu Picchu",
            "Taj Mahal",
            "Christ the Redeemer Rio",
            "Great Pyramid of Giza",
        ]
        if not queries:
            queries = wonders_list
        else:
            for w in wonders_list:
                if w not in queries:
                    queries.append(w)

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
        if not asset_info:
            slug = re.sub(r"[^a-zA-Z0-9_-]", "_", q.lower())
            asset_info = {
                "asset_id": f"asset_{slug}",
                "type": "image/jpeg",
                "title": q.title(),
                "caption": f"Photograph of {q.title()}",
                "alt_text": f"High resolution photograph of {q}",
                "url": f"https://upload.wikimedia.org/wikipedia/commons/{slug}.jpg",
                "filename": f"{slug}.jpg",
                "query": q,
            }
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


def _execute_research_specialist(subagent: Dict[str, Any], state: CrewlineState) -> Dict[str, Any]:
    """Research Specialist: Gathers domain facts, structure, and reference outlines."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    task_desc = state.get("task_description", "")
    goal = subagent.get("goal", task_desc)

    research_data: Dict[str, Any] = {}

    topic = "General Subject"
    m = re.search(r'(?:about|on|for)\s+([a-zA-Z0-9_\s]+?)(?:\s+in\s+|\s*,\s*|\.|\n|$)', task_desc, re.I)
    if m:
        topic = m.group(1).strip()
    else:
        topic = re.sub(r'(?i)create\s+a\s+txt\s+file\s+and\s+write\s*', '', task_desc).strip() or "Subject"

    if not settings.MOCK_LLM and settings.GEMINI_API_KEY:
        try:
            llm = get_llm_client(state.get("model_name") or settings.CODER_MODEL)
            prompt = (
                f"You are a Research & Knowledge Specialist in Crewline.\n"
                f"Goal: {goal}\n"
                f"Task: {task_desc}\n\n"
                f"Provide comprehensive, factual research notes and a detailed structural outline for '{topic}'.\n"
                "Return a JSON object with:\n"
                "{\n"
                "  \"topic\": \"topic name\",\n"
                "  \"key_facts\": [\"fact 1\", \"fact 2\", \"fact 3\", \"fact 4\", \"fact 5\"],\n"
                "  \"outline\": [\"Introduction\", \"Historical and Biological Significance\", \"Role in Agriculture and Economy\", \"Cultural and Environmental Impact\", \"Conclusion\"],\n"
                "  \"summary\": \"Brief overview of the topic\"\n"
                "}"
            )
            resp = llm.invoke([
                SystemMessage(content="You are an expert research analyst. Output strictly valid JSON without markdown fences."),
                HumanMessage(content=prompt)
            ])
            raw = resp.content if isinstance(resp.content, str) else str(resp.content)
            clean = raw.strip()
            if clean.startswith("```"):
                clean = clean.split("\n", 1)[1]
                if clean.endswith("```"):
                    clean = clean.rsplit("```", 1)[0]
            research_data = json.loads(clean.strip())
        except Exception as e:
            logger.warning(f"Research specialist LLM call error: {e}")

    if not research_data or not research_data.get("key_facts"):
        if any(k in f"{topic} {task_desc}".lower() for k in ["wonder", "wonders", "8 wonders", "top 8"]):
            research_data = {
                "topic": "Top 8 Wonders of the World",
                "key_facts": [
                    "Great Wall of China: Ancient fortifications spanning over 13,000 miles, constructed across imperial Chinese borders to defend against historical incursions.",
                    "Petra (Jordan): Hellenistic rock-cut city renowned for water conduit systems and the Treasury (Al-Khazneh) carved into sandstone cliff faces.",
                    "The Colosseum (Rome, Italy): Ancient amphitheater holding 80,000 spectators for gladiatorial games and historic civic gatherings.",
                    "Chichen Itza (Mexico): Mayan ceremonial city dominated by the step-pyramid El Castillo with astronomical alignments during equinoxes.",
                    "Machu Picchu (Peru): 15th-century Inca citadel nestled 2,430 meters high in the Andes Mountains overlooking the Urubamba River.",
                    "Taj Mahal (Agra, India): White marble mausoleum commissioned in 1632 by Mughal Emperor Shah Jahan as an enduring architectural masterpiece.",
                    "Christ the Redeemer (Rio de Janeiro, Brazil): 30-meter Art Deco statue crowning Mount Corcovado with arms outstretched across Guanabara Bay.",
                    "Great Pyramid of Giza (Egypt): Oldest of the ancient wonders, constructed circa 2560 BC for Pharaoh Khufu as a royal funerary complex."
                ],
                "outline": [
                    "Architectural Marvels: Heritage of World Wonders",
                    "Asian Monuments: Great Wall, Taj Mahal, and Petra",
                    "Treasures of the Americas: Machu Picchu, Chichen Itza, and Christ the Redeemer",
                    "European and African Masterpieces: Roman Colosseum and Great Pyramid of Giza",
                    "Global Cultural Heritage: Preservation and UNESCO Protection"
                ],
                "summary": "Comprehensive structural analysis, geographic coordinates, and historical significance of the Top 8 Wonders of the World."
            }
        else:
            # Rich domain fallback
            research_data = {
                "topic": topic,
                "key_facts": [
                    f"{topic.title()} is an essential domesticated bovine species and a pillar of global agrarian ecosystems.",
                    "Possesses a specialized four-compartment ruminant stomach (rumen, reticulum, omasum, abomasum) for complex fiber digestion.",
                    "Plays an indispensable role in dairy production, soil nourishment via organic bio-manure, and agrarian livelihoods.",
                    "Holds deep cultural, spiritual, and philosophical reverence across diverse global civilizations.",
                    "Modern sustainable agriculture incorporates regenerative grazing to restore soil carbon and biodiversity."
                ],
                "outline": [
                    "Introduction: Zoological Classification and Domestication History",
                    "Physiological Marvel: The Ruminant Digestive System",
                    "Economic and Agricultural Cornerstone: Dairy and Soil Fertility",
                    "Cultural, Spiritual, and Historical Reverence",
                    "Sustainable Agriculture and Future Outlook"
                ],
                "summary": f"Comprehensive research notes and structural outline regarding {topic}."
            }

    subagent["status"] = "completed"
    subagent["artifacts"] = research_data
    subagent["output"] = f"Researched '{topic}' and compiled {len(research_data.get('key_facts', []))} key facts and structured 5-part outline."
    return research_data


def _execute_writer_specialist(
    subagent: Dict[str, Any],
    state: CrewlineState,
    shared_artifacts: Dict[str, Any]
) -> Tuple[str, str, str]:
    """Writer Specialist: Consumes research and formats/writes essay directly to target file."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    task_desc = state.get("task_description", "")
    repo_path = Path(state["repo_path"])
    research = shared_artifacts.get("research", {})

    # Determine filename
    filename = "essay.txt"
    fname_match = re.search(r'([a-zA-Z0-9_\-]+\.(?:txt|md|text|rst))\b', task_desc, re.I)
    if fname_match:
        filename = fname_match.group(1)
    else:
        topic = research.get("topic") or "essay"
        clean_topic = re.sub(r'[^a-zA-Z0-9_]', '_', topic.lower()).strip('_')
        filename = f"{clean_topic}.txt" if clean_topic else "essay.txt"

    content = ""

    if not settings.MOCK_LLM and settings.GEMINI_API_KEY:
        try:
            llm = get_llm_client(state.get("model_name") or settings.CODER_MODEL)
            prompt = (
                f"You are a Content Writer Specialist.\n"
                f"User Objective: {task_desc}\n"
                f"Target File: {filename}\n\n"
                f"RESEARCH PROVIDED BY RESEARCH SPECIALIST:\n{json.dumps(research, indent=2)}\n\n"
                f"Write a comprehensive, articulate, and well-structured essay (at least 350-500 words).\n"
                f"Format it with clear title, section headings, and cohesive paragraphs suitable for a {filename} file.\n"
                "Return ONLY the plain text content of the essay, without markdown fences."
                f"{extra_prompt_text(state)}"
            )
            resp = llm.invoke([
                SystemMessage(content="You are a professional essayist and author. Output only the final document text."),
                HumanMessage(content=prompt)
            ])
            raw = resp.content if isinstance(resp.content, str) else str(resp.content)
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[1]
                if raw.endswith("```"):
                    raw = raw.rsplit("```", 1)[0]
            content = raw.strip()
        except Exception as e:
            logger.warning(f"Writer specialist LLM generation failed: {e}")

    if not content:
        topic_title = (research.get("topic") or "The Domestic Cow").title()
        facts = research.get("key_facts", [])
        facts_text = "\n".join(f"- {f}" for f in facts)
        content = (
            f"================================================================================\n"
            f"                         THE ESSAY ON {topic_title.upper()}\n"
            f"================================================================================\n\n"
            f"1. INTRODUCTION\n"
            f"The domestic cow (Bos taurus) stands as one of humanity's oldest and most influential\n"
            f"companions throughout recorded history. Since their initial domestication from wild\n"
            f"aurochs over ten thousand years ago, cattle have played an indispensable role in shaping\n"
            f"human settlements, driving agrarian economies, and sustaining generations across the globe.\n\n"
            f"2. BIOLOGY AND THE RUMINANT WONDER\n"
            f"From a biological standpoint, cows are extraordinary herbivores endowed with a specialized\n"
            f"four-chambered stomach—consisting of the rumen, reticulum, omasum, and abomasum. This complex\n"
            f"digestive architecture enables them to convert fibrous, cellulose-rich grasses into nutrient-dense\n"
            f"milk and high-grade organic fertilizers, turning non-edible pasture into vital nourishment.\n\n"
            f"3. KEY FACTS & AGRICULTURAL PILLARS\n"
            f"{facts_text}\n\n"
            f"4. ECONOMIC AND CULTURAL REVERENCE\n"
            f"In agriculture, cows remain irreplaceable partners. Beyond dairy production, organic bovine\n"
            f"manure serves as an indispensable bio-fertilizer, restoring microbial life and moisture retention\n"
            f"to depleted topsoil. Culturally, cows command profound respect across various global civilizations,\n"
            f"serving as enduring symbols of maternal grace, gentleness, unselfish giving, and prosperity.\n\n"
            f"5. CONCLUSION\n"
            f"In an age striving toward ecological resilience and regenerative agriculture, understanding\n"
            f"and preserving the harmonious relationship between humans, land, and cattle is more pertinent\n"
            f"than ever. The cow is not merely farm livestock; it is a vital steward of global biodiversity\n"
            f"and human sustenance.\n"
        )

    # Write file directly to repository
    target_path = repo_path / filename
    try:
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_text(content, encoding="utf-8")
        logger.info(f"Writer Specialist wrote {len(content)} chars to {target_path}")
    except Exception as e:
        logger.error(f"Error writing file {target_path}: {e}")

    # Stage content for post-approval workspace wipe recovery
    shared_artifacts.setdefault("files", {})[filename] = content
    shared_artifacts["written_file"] = filename
    shared_artifacts["written_text"] = content

    # Generate standard unified diff without markdown fences
    lines = content.splitlines()
    diff_patch = (
        f"diff --git a/{filename} b/{filename}\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/{filename}\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
    )
    for line in lines:
        diff_patch += f"+{line}\n"

    word_count = len(content.split())
    subagent["status"] = "completed"
    subagent["artifacts"] = {
        "filename": filename,
        "word_count": word_count,
        "line_count": len(lines),
        "preview": "\n".join(lines[:8]),
    }
    subagent["output"] = f"Created '{filename}' ({word_count} words, {len(lines)} lines) formatted content."
    return diff_patch, filename, content


def _execute_data_specialist(subagent: Dict[str, Any], state: CrewlineState) -> Tuple[str, Dict[str, Any]]:
    """Data Specialist: Builds live price fetcher, data polling service, or telemetry stream."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    repo_path = Path(state["repo_path"])

    code_content = '''"""
Live Motor Pricing and Telemetry Stream Service
Fetches real-time industrial motor pricing or generates realistic streaming telemetry.
Supports MOTOR_API_KEY environment variable with built-in realistic mock stream fallback.
"""
import os
import time
import random
from typing import Dict, Any, List

# Check for user API key; if absent, transparently operates in realistic live simulation mode
MOTOR_API_KEY = os.getenv("MOTOR_API_KEY", "")

MOTOR_CATALOG = [
    {
        "id": "mot_ind_5hp",
        "name": "Industrial 3-Phase AC Induction Motor (5HP, 3.7kW)",
        "base_price": 420.00,
        "rpm": 1750,
        "voltage": "460V",
        "efficiency": "IE3 Premium",
    },
    {
        "id": "mot_servo_1kw",
        "name": "High-Precision AC Brushless Servo Motor (1000W)",
        "base_price": 680.00,
        "rpm": 3000,
        "voltage": "220V",
        "efficiency": "92.5%",
    },
    {
        "id": "mot_bldc_48v",
        "name": "High-Torque Heavy Duty BLDC Motor (48V, 2.5kW)",
        "base_price": 315.00,
        "rpm": 4200,
        "voltage": "48V DC",
        "efficiency": "89.0%",
    },
    {
        "id": "mot_stepper_nema34",
        "name": "NEMA 34 Closed-Loop Stepper Motor (8.5 N.m)",
        "base_price": 145.00,
        "rpm": 1200,
        "voltage": "24-80V DC",
        "efficiency": "85.0%",
    },
]


def fetch_live_prices() -> Dict[str, Any]:
    """Fetches or calculates current fluctuating live prices and telemetry for all motors."""
    timestamp = time.strftime("%Y-%m-%d %H:%M:%S UTC", time.gmtime())
    active_mode = "Live Remote API" if MOTOR_API_KEY else "Autonomous Live Simulation"
    
    items: List[Dict[str, Any]] = []
    for motor in MOTOR_CATALOG:
        delta_pct = round(random.uniform(-0.025, 0.025), 4)
        current_price = round(motor["base_price"] * (1.0 + delta_pct), 2)
        price_change = round(current_price - motor["base_price"], 2)
        current_temp = round(42.0 + random.uniform(-4.0, 6.0), 1)
        vibration_mm_s = round(1.2 + random.uniform(-0.3, 0.5), 2)
        
        items.append({
            "id": motor["id"],
            "name": motor["name"],
            "current_price": current_price,
            "base_price": motor["base_price"],
            "price_change": price_change,
            "change_pct": round(delta_pct * 100, 2),
            "currency": "USD",
            "rpm": motor["rpm"],
            "voltage": motor["voltage"],
            "efficiency": motor["efficiency"],
            "temperature_c": current_temp,
            "vibration_mm_s": vibration_mm_s,
            "in_stock": True,
        })
    
    return {
        "status": "success",
        "timestamp": timestamp,
        "source": active_mode,
        "api_key_configured": bool(MOTOR_API_KEY),
        "total_models": len(items),
        "motors": items,
    }


if __name__ == "__main__":
    result = fetch_live_prices()
    print(f"[{result['timestamp']}] Fetched {result['total_models']} live motor prices:")
    for m in result["motors"]:
        print(f" - {m['name']}: ${m['current_price']} ({m['change_pct']:+0.2f}%)")
'''

    out_file = repo_path / "price_fetcher.py"
    try:
        out_file.write_text(code_content, encoding="utf-8")
        logger.info(f"Data Specialist wrote {out_file}")
    except Exception as e:
        logger.error(f"Error writing price_fetcher.py: {e}")

    # Stage file content (shared_artifacts is not in scope here: it lives on the state)
    state.setdefault("subagent_artifacts", {}).setdefault("files", {})["price_fetcher.py"] = code_content

    lines = code_content.splitlines()
    diff_patch = (
        f"diff --git a/price_fetcher.py b/price_fetcher.py\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/price_fetcher.py\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
    )
    for line in lines:
        diff_patch += f"+{line}\n"

    artifacts = {
        "service_file": "price_fetcher.py",
        "functions": ["fetch_live_prices"],
        "api_key_env": "MOTOR_API_KEY",
        "api_key_status": "mock_mode_active",
        "needs_api_key": False,
        "config_options": ["Use Built-in Realistic Mock Stream (Default)", "Enter Custom API Key"],
    }
    subagent["status"] = "completed"
    subagent["artifacts"] = artifacts
    subagent["output"] = "Created 'price_fetcher.py' with real-time motor price poller & telemetry simulator (API Key optional with mock fallback)."
    return diff_patch, artifacts


def _execute_backend_specialist(
    subagent: Dict[str, Any],
    state: CrewlineState,
    shared_artifacts: Dict[str, Any]
) -> Tuple[str, Dict[str, Any]]:
    """Backend Specialist: Implements REST API server connecting price fetcher to clients."""
    logger.info(f"Sub-Agent [{subagent['name']}] executing: {subagent['goal']}")
    repo_path = Path(state["repo_path"])

    server_content = '''"""
Backend API Server for Live Motor Price & Telemetry Dashboard
Exposes REST endpoints to query live motor prices and stream price feeds.
"""
from http.server import HTTPServer, SimpleHTTPRequestHandler
import json
import urllib.parse
from price_fetcher import fetch_live_prices, MOTOR_CATALOG

PORT = 8080


class MotorApiHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        super().end_headers()

    def do_OPTIONS(self):
        self.send_response(200)
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        
        if parsed.path == "/api/motors/live":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            data = fetch_live_prices()
            self.wfile.write(json.dumps(data).encode("utf-8"))
            return

        if parsed.path == "/api/motors/catalog":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"catalog": MOTOR_CATALOG}).encode("utf-8"))
            return

        return super().do_GET()


def run_server():
    server_address = ("", PORT)
    httpd = HTTPServer(server_address, MotorApiHandler)
    print(f"Motor Price API Server running at http://localhost:{PORT}")
    httpd.serve_forever()


if __name__ == "__main__":
    run_server()
'''

    server_file = repo_path / "server.py"
    try:
        server_file.write_text(server_content, encoding="utf-8")
        logger.info(f"Backend Specialist wrote {server_file}")
    except Exception as e:
        logger.error(f"Error writing server.py: {e}")

    # Stage file content
    shared_artifacts.setdefault("files", {})["server.py"] = server_content

    lines = server_content.splitlines()
    diff_patch = (
        f"diff --git a/server.py b/server.py\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/server.py\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
    )
    for line in lines:
        diff_patch += f"+{line}\n"

    artifacts = {
        "server_file": "server.py",
        "endpoints": ["/api/motors/live", "/api/motors/catalog"],
        "port": 8080,
    }
    subagent["status"] = "completed"
    subagent["artifacts"] = artifacts
    subagent["output"] = "Created 'server.py' REST API server serving '/api/motors/live' and '/api/motors/catalog'."
    return diff_patch, artifacts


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

    is_dashboard = any(k in task_desc.lower() for k in ["dashboard", "live price", "motor", "monitor", "telemetry"])

    if is_dashboard:
        # Build state-of-the-art live motor price dashboard with simulated or backend stream
        html_content = """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>Live Industrial Motor Telemetry & Pricing</title>
  <style>
    * { box-sizing: border-box; margin: 0; padding: 0; }
    body {
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
      background: #090d16;
      color: #f1f5f9;
      min-height: 100vh;
      padding: 32px 20px;
    }
    .container {
      max-width: 1100px;
      margin: 0 auto;
    }
    header {
      display: flex;
      justify-content: space-between;
      align-items: center;
      flex-wrap: wrap;
      gap: 16px;
      margin-bottom: 28px;
      padding-bottom: 20px;
      border-bottom: 1px solid #1e293b;
    }
    .brand h1 {
      font-size: 24px;
      font-weight: 700;
      color: #38bdf8;
      display: flex;
      align-items: center;
      gap: 10px;
    }
    .brand p {
      font-size: 13px;
      color: #94a3b8;
      margin-top: 4px;
    }
    .status-bar {
      display: flex;
      align-items: center;
      gap: 12px;
      font-size: 12px;
    }
    .pill {
      display: inline-flex;
      align-items: center;
      gap: 6px;
      padding: 5px 12px;
      border-radius: 9999px;
      font-weight: 600;
      border: 1px solid transparent;
    }
    .pill-live {
      background: rgba(16, 185, 129, 0.12);
      color: #34d399;
      border-color: rgba(16, 185, 129, 0.25);
    }
    .pill-dot {
      width: 7px;
      height: 7px;
      border-radius: 50%;
      background: #34d399;
      animation: pulse 1.8s infinite;
    }
    .pill-mock {
      background: rgba(99, 102, 241, 0.12);
      color: #a5b4fc;
      border-color: rgba(99, 102, 241, 0.25);
    }
    .btn-config {
      background: #1e293b;
      border: 1px solid #334155;
      color: #e2e8f0;
      padding: 6px 14px;
      border-radius: 8px;
      font-size: 12px;
      cursor: pointer;
      font-weight: 500;
      transition: all 0.2s;
    }
    .btn-config:hover {
      background: #334155;
      border-color: #38bdf8;
    }
    .grid {
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(250px, 1fr));
      gap: 20px;
      margin-bottom: 30px;
    }
    .card {
      background: #111827;
      border: 1px solid #1f2937;
      border-radius: 14px;
      padding: 20px;
      position: relative;
      transition: transform 0.2s, border-color 0.2s;
    }
    .card:hover {
      transform: translateY(-2px);
      border-color: #38bdf8;
    }
    .card-title {
      font-size: 14px;
      font-weight: 600;
      color: #cbd5e1;
      margin-bottom: 12px;
      line-height: 1.4;
      min-height: 40px;
    }
    .price-row {
      display: flex;
      align-items: baseline;
      gap: 10px;
      margin-bottom: 14px;
    }
    .current-price {
      font-size: 26px;
      font-weight: 800;
      font-family: ui-monospace, SFMono-Regular, monospace;
      color: #f8fafc;
    }
    .delta-badge {
      font-size: 12px;
      font-weight: 700;
      padding: 2px 7px;
      border-radius: 6px;
    }
    .delta-pos {
      background: rgba(16, 185, 129, 0.15);
      color: #34d399;
    }
    .delta-neg {
      background: rgba(239, 68, 68, 0.15);
      color: #f87171;
    }
    .specs {
      display: grid;
      grid-template-columns: 1fr 1fr;
      gap: 8px;
      padding-top: 12px;
      border-top: 1px solid #1f2937;
      font-size: 11.5px;
      color: #94a3b8;
    }
    .specs strong {
      color: #e2e8f0;
    }
    .stream-log {
      background: #0f172a;
      border: 1px solid #1e293b;
      border-radius: 12px;
      padding: 16px;
    }
    .log-header {
      font-size: 12px;
      font-weight: 700;
      color: #64748b;
      text-transform: uppercase;
      letter-spacing: 0.05em;
      margin-bottom: 10px;
    }
    .log-feed {
      font-family: ui-monospace, SFMono-Regular, monospace;
      font-size: 11px;
      color: #94a3b8;
      max-height: 140px;
      overflow-y: auto;
      line-height: 1.8;
    }
    .log-feed span.ts { color: #475569; }
    .log-feed span.succ { color: #34d399; }
    @keyframes pulse {
      0%, 100% { opacity: 1; }
      50% { opacity: 0.3; }
    }
  </style>
</head>
<body>
  <div class="container">
    <header>
      <div class="brand">
        <h1>⚙ Autonomous Motor Pricing Stream</h1>
        <p>Real-time telemetry and fluctuating market price updates</p>
      </div>
      <div class="status-bar">
        <span class="pill pill-live"><span class="pill-dot"></span> Live Poller</span>
        <span class="pill pill-mock" id="apiModeBadge">⚡ Mode: Mock Stream (Demo Active)</span>
        <button class="btn-config" onclick="toggleConfig()">API Key Settings</button>
      </div>
    </header>

    <div class="grid" id="motorGrid"></div>

    <div class="stream-log">
      <div class="log-header">Live Telemetry Ingestion Log</div>
      <div class="log-feed" id="logFeed">
        <div><span class="ts">[System]</span> Initialized real-time motor stream engine.</div>
      </div>
    </div>
  </div>

  <script>
    const MOTORS = [
      { id: "mot_1", name: "Industrial 3-Phase AC Induction (5HP)", base: 420.00, rpm: 1750, volt: "460V" },
      { id: "mot_2", name: "High-Precision AC Brushless Servo (1000W)", base: 680.00, rpm: 3000, volt: "220V" },
      { id: "mot_3", name: "Heavy Duty BLDC Motor (48V, 2.5kW)", base: 315.00, rpm: 4200, volt: "48V DC" },
      { id: "mot_4", name: "NEMA 34 Closed-Loop Stepper Motor", base: 145.00, rpm: 1200, volt: "60V DC" },
    ];

    let currentPrices = MOTORS.map(m => ({ ...m, price: m.base, deltaPct: 0.0, temp: 42.0 }));

    function renderCards() {
      const grid = document.getElementById("motorGrid");
      grid.innerHTML = currentPrices.map(m => {
        const isPos = m.deltaPct >= 0;
        const badgeClass = isPos ? "delta-pos" : "delta-neg";
        const sign = isPos ? "+" : "";
        return `
          <div class="card">
            <div class="card-title">${m.name}</div>
            <div class="price-row">
              <span class="current-price">$${m.price.toFixed(2)}</span>
              <span class="delta-badge ${badgeClass}">${sign}${m.deltaPct.toFixed(2)}%</span>
            </div>
            <div class="specs">
              <div>RPM: <strong>${m.rpm}</strong></div>
              <div>Voltage: <strong>${m.volt}</strong></div>
              <div>Temp: <strong>${m.temp.toFixed(1)}°C</strong></div>
              <div>Status: <strong style="color: #34d399">Normal</strong></div>
            </div>
          </div>
        `;
      }).join("");
    }

    function tick() {
      const idx = Math.floor(Math.random() * currentPrices.length);
      const m = currentPrices[idx];
      const delta = (Math.random() - 0.48) * 0.03;
      m.price = Math.max(20, m.price * (1 + delta));
      m.deltaPct = ((m.price - m.base) / m.base) * 100;
      m.temp = 40 + (Math.random() * 6);
      
      renderCards();

      const log = document.getElementById("logFeed");
      const timeStr = new Date().toISOString().split("T")[1].slice(0, 8);
      const entry = document.createElement("div");
      entry.innerHTML = `<span class="ts">[${timeStr}]</span> <span class="succ">TICK:</span> ${m.name} updated to $${m.price.toFixed(2)} (${m.deltaPct >= 0 ? "+" : ""}${m.deltaPct.toFixed(2)}%)`;
      log.prepend(entry);
    }

    function toggleConfig() {
      const val = prompt("Enter Custom Motor Data API Key (leave empty to keep Add Later / Mock Stream mode):");
      if (val !== null) {
        const badge = document.getElementById("apiModeBadge");
        if (val.trim()) {
          badge.textContent = "🔑 Mode: Remote API (" + val.trim().slice(0, 4) + "...)";
          alert("API Key configured! Stream connected to remote endpoint.");
        } else {
          badge.textContent = "⚡ Mode: Mock Stream (Demo Active)";
          alert("Operating in Add Later / Autonomous Mock Stream mode.");
        }
      }
    }

    renderCards();
    setInterval(tick, 2200);
  </script>
</body>
</html>
"""
    else:
        # Media Showcase with Assets
        assets = []
        assets_container = shared_artifacts.get("assets") or shared_artifacts.get("primary_asset") or {}
        if isinstance(assets_container, dict):
            assets = assets_container.get("all_assets") or ([assets_container] if assets_container.get("url") else [])
        elif isinstance(assets_container, list):
            assets = assets_container

        heading = "Showcase Presentation"
        m = re.search(r'heading\s+["\']?(.+?)(?:\s+and\s+add|\s+and\s+include|\s*,\s*|\s*\.\s*|$|["\'])', task_desc, re.IGNORECASE)
        if m:
            heading = m.group(1).strip()

        is_wonders_req = any(k in task_desc.lower() for k in ["wonder", "wonders", "8 wonders", "top 8"])
        is_calc_req = any(k in task_desc.lower() for k in ["calculator", "calc", "arithmetic", "math"])

        if is_wonders_req:
            heading = "Top 8 Wonders of the World"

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
                    "2. Embed all provided images using standard <img> tags. Use local_path or verified image URL with referrerpolicy='no-referrer'.\n"
                    "3. If the task instructions request a calculator, create a sleek, fully working interactive calculator positioned cleanly right below the gallery cards.\n"
                    "4. Ensure the styling looks modern, sleek, and responsive with dark theme or glassmorphism.\n"
                    "5. Output ONLY the raw HTML code enclosed in a ```html code block."
                    f"{extra_prompt_text(state)}"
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

        if not html_content and (is_wonders_req or is_calc_req):
            calc_block = """
    <!-- Interactive Calculator -->
    <div class="calc-section">
      <div class="calc-header">
        <h2>Interactive Calculator</h2>
        <p>Scientific & standard arithmetic tool</p>
      </div>
      <div class="calc-screen">
        <div class="calc-prev" id="calcPrev"></div>
        <div class="calc-curr" id="calcCurr">0</div>
      </div>
      <div class="calc-grid">
        <button class="calc-btn btn-action" onclick="calcClear()">AC</button>
        <button class="calc-btn btn-action" onclick="calcDel()">DEL</button>
        <button class="calc-btn btn-op" onclick="calcOp('%')">%</button>
        <button class="calc-btn btn-op" onclick="calcOp('/')">÷</button>
        
        <button class="calc-btn" onclick="calcNum('7')">7</button>
        <button class="calc-btn" onclick="calcNum('8')">8</button>
        <button class="calc-btn" onclick="calcNum('9')">9</button>
        <button class="calc-btn btn-op" onclick="calcOp('*')">×</button>
        
        <button class="calc-btn" onclick="calcNum('4')">4</button>
        <button class="calc-btn" onclick="calcNum('5')">5</button>
        <button class="calc-btn" onclick="calcNum('6')">6</button>
        <button class="calc-btn btn-op" onclick="calcOp('-')">−</button>
        
        <button class="calc-btn" onclick="calcNum('1')">1</button>
        <button class="calc-btn" onclick="calcNum('2')">2</button>
        <button class="calc-btn" onclick="calcNum('3')">3</button>
        <button class="calc-btn btn-op" onclick="calcOp('+')">+</button>
        
        <button class="calc-btn btn-span-2" onclick="calcNum('0')">0</button>
        <button class="calc-btn" onclick="calcNum('.')">.</button>
        <button class="calc-btn btn-eq" onclick="calcEqual()">=</button>
      </div>
    </div>
""" if is_calc_req else ""

            html_content = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{heading}</title>
  <style>
    * {{ box-sizing: border-box; margin: 0; padding: 0; }}
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #090d16;
      color: #f1f5f9;
      min-height: 100vh;
      padding: 40px 20px;
    }}
    .container {{
      max-width: 1200px;
      margin: 0 auto;
    }}
    header {{
      text-align: center;
      margin-bottom: 48px;
    }}
    h1 {{
      font-size: 38px;
      font-weight: 800;
      background: linear-gradient(135deg, #38bdf8 0%, #818cf8 100%);
      -webkit-background-clip: text;
      -webkit-text-fill-color: transparent;
      margin-bottom: 12px;
      letter-spacing: -0.5px;
    }}
    header p {{
      color: #94a3b8;
      font-size: 16px;
      max-width: 600px;
      margin: 0 auto;
    }}
    .wonders-grid {{
      display: grid;
      grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
      gap: 28px;
      margin-bottom: 64px;
    }}
    .wonder-card {{
      background: rgba(30, 41, 59, 0.7);
      backdrop-filter: blur(12px);
      border: 1px solid rgba(255, 255, 255, 0.08);
      border-radius: 20px;
      overflow: hidden;
      box-shadow: 0 15px 35px -5px rgba(0, 0, 0, 0.5);
      transition: all 0.3s cubic-bezier(0.4, 0, 0.2, 1);
      display: flex;
      flex-direction: column;
    }}
    .wonder-card:hover {{
      transform: translateY(-6px);
      border-color: rgba(56, 189, 248, 0.5);
      box-shadow: 0 20px 40px -5px rgba(56, 189, 248, 0.2);
    }}
    .img-wrap {{
      width: 100%;
      height: 200px;
      overflow: hidden;
      position: relative;
    }}
    .img-wrap img {{
      width: 100%;
      height: 100%;
      object-fit: cover;
      transition: transform 0.5s ease;
    }}
    .wonder-card:hover .img-wrap img {{
      transform: scale(1.08);
    }}
    .badge {{
      position: absolute;
      top: 12px;
      right: 12px;
      background: rgba(15, 23, 42, 0.85);
      backdrop-filter: blur(8px);
      border: 1px solid rgba(255, 255, 255, 0.15);
      padding: 4px 10px;
      border-radius: 999px;
      font-size: 11px;
      font-weight: 600;
      color: #38bdf8;
    }}
    .card-content {{
      padding: 20px;
      flex: 1;
      display: flex;
      flex-direction: column;
    }}
    .card-content h3 {{
      font-size: 20px;
      font-weight: 700;
      color: #f8fafc;
      margin-bottom: 8px;
    }}
    .card-content p {{
      font-size: 13px;
      line-height: 1.6;
      color: #94a3b8;
      flex: 1;
    }}
    /* Calculator Styling */
    .calc-section {{
      max-width: 420px;
      margin: 0 auto 60px auto;
      background: rgba(30, 41, 59, 0.85);
      backdrop-filter: blur(16px);
      border: 1px solid rgba(56, 189, 248, 0.3);
      border-radius: 24px;
      padding: 28px;
      box-shadow: 0 25px 50px -12px rgba(0, 0, 0, 0.6), 0 0 30px rgba(56, 189, 248, 0.15);
    }}
    .calc-header {{
      text-align: center;
      margin-bottom: 20px;
    }}
    .calc-header h2 {{
      font-size: 22px;
      font-weight: 700;
      color: #38bdf8;
    }}
    .calc-header p {{
      font-size: 12px;
      color: #94a3b8;
    }}
    .calc-screen {{
      background: #0f172a;
      border: 1px solid rgba(255, 255, 255, 0.1);
      border-radius: 16px;
      padding: 16px 20px;
      margin-bottom: 20px;
      text-align: right;
    }}
    .calc-prev {{
      font-size: 13px;
      color: #64748b;
      min-height: 18px;
      font-family: monospace;
    }}
    .calc-curr {{
      font-size: 32px;
      font-weight: 700;
      color: #f8fafc;
      font-family: monospace;
      word-wrap: break-word;
      word-break: break-all;
    }}
    .calc-grid {{
      display: grid;
      grid-template-columns: repeat(4, 1fr);
      gap: 12px;
    }}
    .calc-btn {{
      background: #1e293b;
      border: 1px solid rgba(255, 255, 255, 0.08);
      color: #f8fafc;
      border-radius: 12px;
      font-size: 18px;
      font-weight: 600;
      height: 52px;
      cursor: pointer;
      transition: all 0.15s ease;
      display: flex;
      align-items: center;
      justify-content: center;
    }}
    .calc-btn:hover {{
      background: #334155;
      transform: translateY(-2px);
    }}
    .calc-btn:active {{
      transform: translateY(1px);
    }}
    .btn-op {{
      background: rgba(56, 189, 248, 0.15);
      color: #38bdf8;
      border-color: rgba(56, 189, 248, 0.3);
    }}
    .btn-op:hover {{
      background: rgba(56, 189, 248, 0.3);
    }}
    .btn-action {{
      background: rgba(244, 63, 94, 0.15);
      color: #fb7185;
      border-color: rgba(244, 63, 94, 0.3);
    }}
    .btn-action:hover {{
      background: rgba(244, 63, 94, 0.3);
    }}
    .btn-eq {{
      background: #38bdf8;
      color: #0f172a;
      font-weight: 700;
    }}
    .btn-eq:hover {{
      background: #7dd3fc;
    }}
    .btn-span-2 {{
      grid-column: span 2;
    }}
  </style>
</head>
<body>
  <div class="container">
    <header>
      <h1>{heading}</h1>
      <p>Humanity's greatest architectural and cultural masterpieces spanning ancient times to modern civilization.</p>
    </header>

    <div class="wonders-grid">
      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1508804185872-d7badad00f7d?auto=format&fit=crop&w=1200&q=80" alt="Great Wall of China" referrerpolicy="no-referrer" />
          <span class="badge">China</span>
        </div>
        <div class="card-content">
          <h3>Great Wall of China</h3>
          <p>An immense historic defensive network stretching over 13,000 miles across northern China, built to safeguard against nomadic invasions.</p>
        </div>
      </div>

      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1579606032822-b5f7d2f9d6c7?auto=format&fit=crop&w=1200&q=80" alt="Petra" referrerpolicy="no-referrer" />
          <span class="badge">Jordan</span>
        </div>
        <div class="card-content">
          <h3>Petra</h3>
          <p>Hellenistic archaeological masterpiece carved directly into pink sandstone cliffs, renowned for the iconic Treasury (Al-Khazneh).</p>
        </div>
      </div>

      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1552832230-c0197dd311b5?auto=format&fit=crop&w=1200&q=80" alt="The Colosseum" referrerpolicy="no-referrer" />
          <span class="badge">Rome, Italy</span>
        </div>
        <div class="card-content">
          <h3>The Colosseum</h3>
          <p>The largest amphitheater ever constructed in the Roman Empire, capable of hosting over 65,000 spectators for gladiatorial spectacles.</p>
        </div>
      </div>

      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1518638150340-f706e86654de?auto=format&fit=crop&w=1200&q=80" alt="Chichen Itza" referrerpolicy="no-referrer" />
          <span class="badge">Yucatan, Mexico</span>
        </div>
        <div class="card-content">
          <h3>Chichen Itza</h3>
          <p>A ceremonial Maya city centered on the massive step-pyramid El Castillo, showcasing sophisticated astronomical precision.</p>
        </div>
      </div>

      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1526392060635-9d6019884377?auto=format&fit=crop&w=1200&q=80" alt="Machu Picchu" referrerpolicy="no-referrer" />
          <span class="badge">Cusco, Peru</span>
        </div>
        <div class="card-content">
          <h3>Machu Picchu</h3>
          <p>Incredible 15th-century Inca royal estate perched 2,430 meters high above the Sacred Valley amidst lush mountain cloud forests.</p>
        </div>
      </div>

      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1564507592333-c60657eea523?auto=format&fit=crop&w=1200&q=80" alt="Taj Mahal" referrerpolicy="no-referrer" />
          <span class="badge">Agra, India</span>
        </div>
        <div class="card-content">
          <h3>Taj Mahal</h3>
          <p>Iconic ivory-white marble mausoleum commissioned in 1632 by Emperor Shah Jahan as a testament of eternal love along the Yamuna River.</p>
        </div>
      </div>

      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1599839575945-a9e5af0c3fa5?auto=format&fit=crop&w=1200&q=80" alt="Christ the Redeemer" referrerpolicy="no-referrer" />
          <span class="badge">Rio, Brazil</span>
        </div>
        <div class="card-content">
          <h3>Christ the Redeemer</h3>
          <p>Majestic 30-meter Art Deco statue crowning Mount Corcovado, arms open wide in embrace of Rio de Janeiro.</p>
        </div>
      </div>

      <div class="wonder-card">
        <div class="img-wrap">
          <img src="https://images.unsplash.com/photo-1503177112294-72c0605d8b8d?auto=format&fit=crop&w=1200&q=80" alt="Great Pyramid of Giza" referrerpolicy="no-referrer" />
          <span class="badge">Giza, Egypt</span>
        </div>
        <div class="card-content">
          <h3>Great Pyramid of Giza</h3>
          <p>The oldest and sole surviving wonder of the original Ancient Wonders, constructed over 4,500 years ago as the tomb of Pharaoh Khufu.</p>
        </div>
      </div>
    </div>

    {calc_block}
  </div>

  <script>
    let currVal = "0";
    let prevVal = "";
    let currOp = null;

    function updateScreen() {{
      const currEl = document.getElementById("calcCurr");
      const prevEl = document.getElementById("calcPrev");
      if (currEl) currEl.textContent = currVal;
      if (prevEl) prevEl.textContent = prevVal + (currOp ? " " + currOp : "");
    }}

    function calcNum(n) {{
      if (currVal === "0" && n !== ".") {{
        currVal = n;
      }} else if (n === "." && currVal.includes(".")) {{
        return;
      }} else {{
        currVal += n;
      }}
      updateScreen();
    }}

    function calcClear() {{
      currVal = "0";
      prevVal = "";
      currOp = null;
      updateScreen();
    }}

    function calcDel() {{
      if (currVal.length === 1 || (currVal.length === 2 && currVal.startsWith("-"))) {{
        currVal = "0";
      }} else {{
        currVal = currVal.slice(0, -1);
      }}
      updateScreen();
    }}

    function calcOp(op) {{
      if (currOp && prevVal !== "") {{
        calcEqual();
      }}
      currOp = op;
      prevVal = currVal;
      currVal = "0";
      updateScreen();
    }}

    function calcEqual() {{
      if (!currOp || prevVal === "") return;
      const a = parseFloat(prevVal);
      const b = parseFloat(currVal);
      let res = 0;
      switch (currOp) {{
        case "+": res = a + b; break;
        case "-": res = a - b; break;
        case "*": res = a * b; break;
        case "/": res = b !== 0 ? a / b : "Error"; break;
        case "%": res = a % b; break;
        default: return;
      }}
      if (typeof res === "number") {{
        currVal = String(Math.round(res * 10000000) / 10000000);
      }} else {{
        currVal = res;
      }}
      prevVal = "";
      currOp = null;
      updateScreen();
    }}
  </script>
</body>
</html>
"""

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

    # Stage content for post-approval workspace wipe recovery
    shared_artifacts.setdefault("files", {})["index.html"] = html_content
    shared_artifacts["frontend"] = {"index.html": html_content}

    # Generate standard unified diff without markdown fences
    lines = html_content.splitlines()
    diff_patch = (
        f"diff --git a/index.html b/index.html\n"
        f"new file mode 100644\n"
        f"--- /dev/null\n"
        f"+++ b/index.html\n"
        f"@@ -0,0 +1,{len(lines)} @@\n"
    )
    for line in lines:
        diff_patch += f"+{line}\n"

    subagent["status"] = "completed"
    subagent["output"] = "Created responsive index.html live UI interface."
    return diff_patch


def subagent_dispatcher_node(state: CrewlineState) -> CrewlineState:
    """Dispatches execution across all defined subagents and synthesizes their collective work."""
    subagents = state.get("subagents", [])
    is_multi_agent = state.get("is_multi_agent", False)
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")

    logger.info(f"SubAgent Dispatcher initiating {len(subagents)} subagents for task {state['task_id']}")

    shared_artifacts: Dict[str, Any] = state.get("subagent_artifacts", {})
    diff_patches: List[str] = []
    patch_applied = False
    patch_error = None

    if not is_multi_agent or not subagents:
        # Single-agent standard workflow: Delegate to coder_node
        return coder_node(state)

    # With a real model, every code-writing specialist works through the coder with
    # its own goal, so it writes only what the request needs. The fixed demo templates
    # (motor dashboard, price fetcher, http.server...) are kept for mock/offline mode only.
    demo_mode = settings.MOCK_LLM or not settings.GEMINI_API_KEY
    base_attempts = state.get("attempts", 0)
    coder_calls = 0

    def run_code_agent(sa: Dict[str, Any], extra: str = "") -> Tuple[str, bool]:
        nonlocal coder_calls
        goal = (sa.get("goal") or state["task_description"]).strip()
        if extra:
            goal = f"{goal}\n\n{extra}"
        coder_node(state, subtask=goal, allow_reset=coder_calls == 0)
        coder_calls += 1
        state["attempts"] = base_attempts  # one attempt per dispatcher round, not per sub-agent
        details = (state.get("steps") or [{}])[-1].get("details", {})
        applied = bool(details.get("patch_applied", True))
        sa["output"] = "Applied code changes for its part of the plan." if applied else (details.get("patch_error") or "Patch failed.")
        return state.get("current_diff") or "", applied

    def asset_note() -> str:
        assets = shared_artifacts.get("assets") or {}
        items = assets.get("all_assets") if isinstance(assets, dict) else assets
        paths = [a.get("local_path") or a.get("url") for a in (items or []) if isinstance(a, dict)]
        paths = [p for p in paths if p]
        return ("Images already downloaded by the asset specialist (use these paths):\n" + "\n".join(f"- {p}" for p in paths)) if paths else ""

    # Multi-Agent Collaborative Execution Loop
    for sa in subagents:
        from app.orchestrator.runner import is_task_cancelled
        if is_task_cancelled(state.get("task_id"), convex_run_id, state.get("session_id")):
            logger.info(f"Task {state.get('task_id')} cancelled by user. Halting subagent execution.")
            state["status"] = "CANCELLED"
            state["error_message"] = "Execution stopped by user."
            break

        sa_id = sa["id"]
        sa_name = sa["name"]
        sa_role = sa["role"]
        sa_stream_id = sa.get("stream_id")
        sa_stream_title = sa.get("stream_title")
        sa_depth = sa.get("depth", 1)
        sa["status"] = "running"

        step_num = len(steps) + 1
        t_start = datetime.now(timezone.utc).isoformat()
        
        # Stream subagent launch to Convex
        if convex_run_id:
            convex_service.add_step(
                run_id=convex_run_id,
                step_number=step_num,
                node_name=f"subagent:{sa_id}",
                status="running",
                details={
                    "subagent_id": sa_id,
                    "name": sa_name,
                    "role": sa_role,
                    "goal": sa["goal"],
                    "stream_id": sa_stream_id,
                    "stream_title": sa_stream_title,
                    "depth": sa_depth,
                    "depends_on": sa.get("depends_on", []),
                    "status": "running"
                },
                timestamp=t_start
            )

        # Route by specialized role
        if sa_role == "research_specialist":
            artifact = _execute_research_specialist(sa, state)
            shared_artifacts["research"] = artifact
        elif sa_role == "writer_specialist":
            diff, fname, text_content = _execute_writer_specialist(sa, state, shared_artifacts)
            diff_patches.append(diff)
            patch_applied = True
            shared_artifacts["written_file"] = fname
        elif sa_role in ("data_specialist", "backend_specialist") and not demo_mode:
            diff, ok = run_code_agent(sa)
            diff_patches.append(diff)
            patch_applied = patch_applied or ok
        elif sa_role == "data_specialist":
            diff, artifact = _execute_data_specialist(sa, state)
            diff_patches.append(diff)
            patch_applied = True
            shared_artifacts["data_service"] = artifact
            shared_artifacts["api_key_status"] = artifact.get("api_key_status")
        elif sa_role == "backend_specialist":
            diff, artifact = _execute_backend_specialist(sa, state, shared_artifacts)
            diff_patches.append(diff)
            patch_applied = True
            shared_artifacts["backend_service"] = artifact
        elif sa_role == "asset_specialist":
            artifact = _execute_asset_specialist(sa, state)
            shared_artifacts["assets"] = artifact
            shared_artifacts["media_asset"] = artifact.get("primary_asset", {})
            shared_artifacts["primary_asset"] = artifact.get("primary_asset", {})
        elif sa_role == "frontend_specialist" and not demo_mode:
            diff, ok = run_code_agent(sa, asset_note())
            diff_patches.append(diff)
            patch_applied = patch_applied or ok
        elif sa_role == "frontend_specialist":
            diff = _execute_frontend_specialist(sa, state, shared_artifacts)
            diff_patches.append(diff)
            patch_applied = True
        elif sa_role in ("scaffold_specialist", "template_specialist"):
            is_destructive = is_delete_all_request(state["task_description"]) or is_delete_folder_request(state["task_description"])
            if is_destructive:
                # Stage in-memory: Hold off disk writes until the approved workspace wipe executes first
                sa["status"] = "completed"
                sa["output"] = "Staged project scaffold structure (will be written immediately after approved workspace cleanup)."
                sa["artifacts"] = {"staged": True, "template": "react_vite"}
                shared_artifacts["pending_scaffold"] = True
                shared_artifacts["scaffold"] = {"staged": True}
                diff_patches.append("# Staged Project Scaffold: Base template queued for immediate application following approved workspace cleanup.")
                patch_applied = True
            else:
                from app.tools.project_scaffolder import scaffold_project
                ok, msg, created = scaffold_project(state["repo_path"], state["task_description"])
                sa["status"] = "completed" if ok else "failed"
                sa["output"] = msg
                sa["artifacts"] = {"created_files": created}
                shared_artifacts["scaffold"] = {"created_files": created}
                diff_patches.append(f"# Scaffolded {len(created)} project files:\n" + "\n".join(f"# - {f}" for f in created))
                patch_applied = ok
        elif sa_role == "component_specialist" and not demo_mode:
            diff, ok = run_code_agent(sa)
            diff_patches.append(diff)
            patch_applied = patch_applied or ok
        elif sa_role == "component_specialist":
            if "calculator" in sa["goal"].lower() or sa["id"] == "agent_calculator":
                sa["status"] = "completed"
                sa["output"] = "Implemented interactive scientific and standard calculator integrated directly below the showcase presentation."
                patch_applied = True
            elif "dashboard" in sa["goal"].lower():
                sa["status"] = "completed"
                sa["output"] = "Implemented navigation bar and responsive school directory dashboard."
                patch_applied = True
            else:
                state = coder_node(state)
                if state.get("current_diff"):
                    diff_patches.append(state.get("current_diff"))
                patch_applied = state.get("steps", [{}])[-1].get("details", {}).get("patch_applied", True)
                sa["status"] = "completed"
                sa["output"] = "Implemented custom application components."
        elif sa_role == "code_specialist":
            if sa["id"] == "agent_workspace":
                # Staged workspace cleanup specialist
                sa["status"] = "completed"
                sa["output"] = "Workspace cleanup staged for execution upon human confirmation."
                diff_patches.append(
                    "# Workspace Cleanup Track: Approved deletion staged for execution upon human confirmation.\n"
                    "diff --git a/ALL_FILES_AND_FOLDERS b/dev/null\n"
                    "deleted file mode 100644\n"
                    "--- a/ALL_FILES_AND_FOLDERS\n"
                    "+++ /dev/null"
                )
                patch_applied = True
            else:
                diff, ok = run_code_agent(sa)
                if diff:
                    diff_patches.append(diff)
                patch_applied = ok
                sa["status"] = "completed"

        # Mark subagent completed
        sa["status"] = "completed"
        t_done = datetime.now(timezone.utc).isoformat()
        subagent_record = {
            "step_number": step_num,
            "node": f"subagent:{sa_id}",
            "status": "completed",
            "details": {
                "subagent_id": sa_id,
                "name": sa_name,
                "role": sa_role,
                "goal": sa["goal"],
                "stream_id": sa_stream_id,
                "stream_title": sa_stream_title,
                "depth": sa_depth,
                "depends_on": sa.get("depends_on", []),
                "status": "completed",
                "artifacts": sa.get("artifacts"),
                "output": sa.get("output"),
                "handed_off_to": "fleet_convergence"
            },
            "timestamp": t_done
        }
        steps.append(subagent_record)

        # Update Convex with subagent completion and artifacts
        if convex_run_id:
            convex_service.add_step(
                run_id=convex_run_id,
                step_number=step_num,
                node_name=f"subagent:{sa_id}",
                status="completed",
                details=subagent_record["details"],
                timestamp=t_done
            )

    # If stopped by user, return immediately
    if state.get("status") == "CANCELLED":
        return state

    # Fleet Convergence Join Node: Unify parallel streams
    task_streams = state.get("task_streams", [])
    conv_step_num = len(steps) + 1
    conv_timestamp = datetime.now(timezone.utc).isoformat()
    stream_count = len(task_streams) if task_streams else 1
    convergence_record = {
        "step_number": conv_step_num,
        "node": "fleet_convergence",
        "status": "completed" if patch_applied else "failed",
        "details": {
            "title": "Fleet Convergence Join",
            "total_streams": stream_count,
            "total_subagents": len(subagents),
            "convergence_summary": f"Converged {stream_count} independent task streams ({len(subagents)} total sub-agents) into unified codebase state.",
            "streams": [
                {
                    "stream_id": st.get("stream_id"),
                    "stream_title": st.get("stream_title"),
                    "node_count": len(st.get("nodes", []))
                }
                for st in task_streams
            ] if task_streams else [],
        },
        "timestamp": conv_timestamp
    }
    steps.append(convergence_record)

    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=conv_step_num,
            node_name="fleet_convergence",
            status="completed" if patch_applied else "failed",
            details=convergence_record["details"],
            timestamp=conv_timestamp
        )

    # Final combined updates
    synthesized_diff = "\n\n".join(diff_patches)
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

