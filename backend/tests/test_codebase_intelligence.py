import os
import pytest
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.tools.codebase_intelligence import CodebaseIntelligence

client = TestClient(app)

@pytest.fixture
def math_calculator_repo(tmp_path):
    repo_dir = tmp_path / "test_repo"
    repo_dir.mkdir()
    
    calc_py = repo_dir / "calc.py"
    calc_py.write_text(
        "class Calculator:\n"
        "    \"\"\"Advanced math calculator class.\"\"\"\n"
        "    def add(self, a, b):\n"
        "        return a + b\n\n"
        "    def divide(self, a, b):\n"
        "        \"\"\"Divide two numbers safely.\"\"\"\n"
        "        if b == 0:\n"
        "            raise ValueError('Cannot divide by zero')\n"
        "        return a / b\n"
    )

    utils_js = repo_dir / "utils.js"
    utils_js.write_text(
        "export function formatCurrency(amount) {\n"
        "    return `$${amount.toFixed(2)}`;\n"
        "}\n\n"
        "export class OrderProcessor {\n"
        "    process(order) {\n"
        "        return order.id;\n"
        "    }\n"
        "}\n"
    )

    sensor_c = repo_dir / "sensor.c"
    sensor_c.write_text(
        "struct SensorData {\n"
        "    int id;\n"
        "    float value;\n"
        "};\n\n"
        "int read_sensor(int pin) {\n"
        "    return pin * 42;\n"
        "}\n"
    )
    return str(repo_dir)


def test_file_tree_generation(math_calculator_repo):
    intel = CodebaseIntelligence(math_calculator_repo)
    tree = intel.get_file_tree()

    assert tree["total_files"] == 3
    assert "calc.py" in tree["ascii_tree"]
    assert "utils.js" in tree["ascii_tree"]
    assert "sensor.c" in tree["ascii_tree"]
    assert "children" in tree["tree_structure"]


def test_ast_symbol_extraction_multi_language(math_calculator_repo):
    intel = CodebaseIntelligence(math_calculator_repo)
    symbols = intel.index_repository_symbols()

    symbol_names = [s.name for s in symbols]
    assert "Calculator" in symbol_names
    assert "Calculator.divide" in symbol_names
    assert "formatCurrency" in symbol_names
    assert "OrderProcessor" in symbol_names
    assert "SensorData" in symbol_names
    assert "read_sensor" in symbol_names


def test_symbol_search(math_calculator_repo):
    intel = CodebaseIntelligence(math_calculator_repo)
    results = intel.search_symbols("divide")
    assert len(results) > 0
    assert results[0]["name"] == "Calculator.divide"
    assert "divide two numbers safely" in results[0]["docstring"].lower()


def test_codebase_grep_search(math_calculator_repo):
    intel = CodebaseIntelligence(math_calculator_repo)
    matches = intel.search_codebase("ValueError")
    assert len(matches) == 1
    assert matches[0]["file_path"] == "calc.py"
    assert "Cannot divide by zero" in matches[0]["line_content"]


def test_file_snippet_reading(math_calculator_repo):
    intel = CodebaseIntelligence(math_calculator_repo)
    snippet_res = intel.read_file_snippet("calc.py", start_line=1, end_line=6)
    assert snippet_res["success"] is True
    assert "class Calculator:" in snippet_res["formatted_snippet"]
    assert snippet_res["start_line"] == 1
    assert snippet_res["end_line"] == 6


def test_task_relevant_context(math_calculator_repo):
    intel = CodebaseIntelligence(math_calculator_repo)
    ctx = intel.get_task_relevant_context("Fix the divide by zero handling in Calculator.divide")
    assert ctx["total_files"] == 3
    assert "calc.py" in ctx["matched_files"]
    assert "Calculator.divide" in ctx["symbols_summary"]
    assert "calc.py" in ctx["target_files_content"]


def test_fastapi_codebase_endpoints(math_calculator_repo):
    # 1. Tree
    resp = client.get(f"/api/codebase/tree?repo_path={math_calculator_repo}")
    assert resp.status_code == 200
    assert resp.json()["total_files"] == 3

    # 2. Symbols
    resp = client.get(f"/api/codebase/symbols?repo_path={math_calculator_repo}&query=Calculator")
    assert resp.status_code == 200
    assert len(resp.json()) >= 1

    # 3. Search
    resp = client.get(f"/api/codebase/search?repo_path={math_calculator_repo}&query=formatCurrency")
    assert resp.status_code == 200
    assert len(resp.json()) == 1
    assert resp.json()[0]["file_path"] == "utils.js"

    # 4. Snippet
    resp = client.get(f"/api/codebase/snippet?repo_path={math_calculator_repo}&file_path=calc.py&start_line=1&end_line=4")
    assert resp.status_code == 200
    assert "class Calculator:" in resp.json()["formatted_snippet"]

    # 5. Context
    resp = client.get(f"/api/codebase/context?repo_path={math_calculator_repo}&task_description=formatCurrency+export")
    assert resp.status_code == 200
    assert "utils.js" in resp.json()["matched_files"]
