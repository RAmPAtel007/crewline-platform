import pytest
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.config import settings
from app.benchmarks.definitions import BENCHMARK_SUITE, BenchmarkTask
from app.benchmarks.evaluator import run_benchmark_task, run_benchmark_suite

client = TestClient(app)


def test_benchmark_suite_definitions():
    """Verify that standardized benchmark tasks are registered with valid configurations."""
    assert len(BENCHMARK_SUITE) >= 5
    task_ids = [t.id for t in BENCHMARK_SUITE]
    assert "task_01_math_calculator" in task_ids
    assert "task_02_jwt_auth" in task_ids
    assert "task_03_json_serializer" in task_ids
    assert "task_04_string_parser" in task_ids
    assert "task_05_security_config" in task_ids

    root = Path(__file__).resolve().parent.parent.parent
    for task in BENCHMARK_SUITE:
        task_dir = root / task.relative_path
        assert task_dir.exists(), f"Task directory {task_dir} must exist"


def test_run_single_benchmark_task():
    """Verify executing an individual benchmark task through the autonomous pipeline."""
    settings.MOCK_LLM = True
    task = BENCHMARK_SUITE[0]
    root = Path(__file__).resolve().parent.parent.parent

    res = run_benchmark_task(task, workspace_root=root)
    assert res.task_id == task.id
    assert res.passed is True
    assert res.status == "SUCCESS"
    assert res.attempts == 1
    assert res.duration_sec >= 0.0
    assert res.security_score == 100


def test_benchmark_suite_metrics_and_markdown():
    """Verify suite execution aggregates metrics and formats scorecard."""
    settings.MOCK_LLM = True
    root = Path(__file__).resolve().parent.parent.parent
    # Test on first 2 tasks for fast verification
    test_tasks = BENCHMARK_SUITE[:2]

    suite_res = run_benchmark_suite(tasks=test_tasks, save_reports=False, workspace_root=root)
    assert suite_res.total_tasks == 2
    assert suite_res.passed_tasks == 2
    assert suite_res.pass_rate_pct == 100.0
    assert suite_res.avg_attempts == 1.0
    assert suite_res.avg_security_score == 100.0

    table_md = suite_res.to_markdown_table()
    assert "# 📊 Crewline Benchmark Evaluation Scorecard" in table_md
    assert "| Task ID | Benchmark Name |" in table_md
    assert "task_01_math_calculator" in table_md
    assert "✅ Pass" in table_md


def test_benchmark_api_endpoints():
    """Verify FastAPI benchmark suite and run endpoints."""
    # 1. GET /api/benchmarks/suite
    res_suite = client.get("/api/benchmarks/suite")
    assert res_suite.status_code == 200
    suite_data = res_suite.json()
    assert len(suite_data) >= 5
    assert any(t["id"] == "task_01_math_calculator" for t in suite_data)

    # 2. POST /api/benchmarks/run (single task run via API)
    res_run = client.post(
        "/api/benchmarks/run",
        json={"task_ids": ["task_01_math_calculator"], "mock": True},
    )
    assert res_run.status_code == 200
    run_data = res_run.json()
    assert run_data["summary"]["total_tasks"] == 1
    assert run_data["summary"]["passed_tasks"] == 1
    assert run_data["summary"]["pass_rate_pct"] == 100.0
    assert "markdown_scorecard" in run_data

    # 3. GET /api/benchmarks/latest
    res_latest = client.get("/api/benchmarks/latest")
    assert res_latest.status_code == 200
    latest_data = res_latest.json()
    assert "summary" in latest_data
    assert latest_data["summary"]["total_tasks"] >= 1
