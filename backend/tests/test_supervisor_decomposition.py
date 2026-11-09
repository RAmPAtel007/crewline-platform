import pytest
from app.agents.supervisor import detect_heuristic_archetype
from app.tools.project_scaffolder import scaffold_project
import tempfile
import shutil
from pathlib import Path


def test_supervisor_decomposes_scaffolding_request():
    prompt = "npm create to create a base of react app"
    archetype, is_multi, req_test, req_review, summary, subagents = detect_heuristic_archetype(prompt)
    
    assert is_multi is True
    assert archetype == "scaffold_project"
    assert len(subagents) == 2
    roles = [sa["role"] for sa in subagents]
    assert "scaffold_specialist" in roles
    assert "component_specialist" in roles


def test_supervisor_decomposes_broad_application_request():
    prompt = "build a complete weather dashboard with live temperature graphs and search"
    archetype, is_multi, req_test, req_review, summary, subagents = detect_heuristic_archetype(prompt)
    
    assert is_multi is True
    assert archetype == "software_fullstack"
    assert len(subagents) >= 2
    roles = [sa["role"] for sa in subagents]
    assert "frontend_specialist" in roles


def test_supervisor_preserves_single_agent_for_targeted_fix():
    prompt = "fix divide function in calc.py"
    archetype, is_multi, req_test, req_review, summary, subagents = detect_heuristic_archetype(prompt)
    
    assert is_multi is False
    assert len(subagents) == 1
    assert subagents[0]["role"] == "code_specialist"


def test_scaffolder_creates_real_files_on_disk():
    temp_dir = tempfile.mkdtemp()
    try:
        ok, msg, created = scaffold_project(temp_dir, "npm create to create a base of react app")
        assert ok is True
        assert len(created) >= 4
        
        # Verify physical files on disk
        package_json = Path(temp_dir) / "package.json"
        index_html = Path(temp_dir) / "index.html"
        src_app = Path(temp_dir) / "src" / "App.jsx"
        
        assert package_json.exists()
        assert index_html.exists()
        assert src_app.exists()
        assert '"name":' in package_json.read_text(encoding="utf-8")
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)

