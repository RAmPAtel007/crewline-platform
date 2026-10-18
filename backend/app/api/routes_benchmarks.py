import json
import logging
from pathlib import Path
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel

from app.benchmarks.definitions import BENCHMARK_SUITE, BenchmarkTask
from app.benchmarks.evaluator import run_benchmark_suite, BenchmarkSuiteResult

logger = logging.getLogger("crewline.api.benchmarks")
router = APIRouter(prefix="/api/benchmarks", tags=["Benchmarks"])


class BenchmarkTaskResponse(BaseModel):
    id: str
    name: str
    category: str
    prompt: str
    max_attempts: int


class RunBenchmarkRequest(BaseModel):
    task_ids: Optional[List[str]] = None
    mock: bool = False


@router.get("/suite", response_model=List[BenchmarkTaskResponse])
def get_benchmark_suite():
    """Returns the list of standardized benchmark tasks available in Crewline."""
    return [
        BenchmarkTaskResponse(
            id=t.id,
            name=t.name,
            category=t.category,
            prompt=t.prompt,
            max_attempts=t.max_attempts,
        )
        for t in BENCHMARK_SUITE
    ]


@router.post("/run")
def run_benchmarks(request: RunBenchmarkRequest = RunBenchmarkRequest()):
    """
    Executes benchmark evaluation across selected or all tasks.
    Returns scorecard and saves markdown/json reports.
    """
    from app.config import settings
    if request.mock:
        settings.MOCK_LLM = True

    tasks_to_run = BENCHMARK_SUITE
    if request.task_ids:
        tasks_to_run = [t for t in BENCHMARK_SUITE if t.id in request.task_ids]
        if not tasks_to_run:
            raise HTTPException(status_code=404, detail="No matching benchmark tasks found")

    try:
        suite_res: BenchmarkSuiteResult = run_benchmark_suite(tasks=tasks_to_run, save_reports=True)
        return {
            "summary": {
                "total_tasks": suite_res.total_tasks,
                "passed_tasks": suite_res.passed_tasks,
                "failed_tasks": suite_res.failed_tasks,
                "pass_rate_pct": suite_res.pass_rate_pct,
                "pass_rate_at_1_pct": suite_res.pass_rate_at_1_pct,
                "avg_attempts": suite_res.avg_attempts,
                "avg_duration_sec": suite_res.avg_duration_sec,
                "avg_security_score": suite_res.avg_security_score,
                "timestamp": suite_res.timestamp,
            },
            "tasks": [
                {
                    "task_id": r.task_id,
                    "name": r.name,
                    "category": r.category,
                    "status": r.status,
                    "passed": r.passed,
                    "attempts": r.attempts,
                    "duration_sec": r.duration_sec,
                    "security_score": r.security_score,
                    "security_risk": r.security_risk,
                }
                for r in suite_res.task_results
            ],
            "markdown_scorecard": suite_res.to_markdown_table(),
        }
    except Exception as e:
        logger.error(f"Error running benchmark evaluation: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/latest")
def get_latest_benchmark_results():
    """Retrieves the latest saved benchmark evaluation scorecard."""
    root = Path(__file__).resolve().parent.parent.parent.parent
    json_path = root / "benchmarks" / "benchmark_results.json"
    if not json_path.exists():
        raise HTTPException(status_code=404, detail="No benchmark results found. Run /api/benchmarks/run first.")

    try:
        data = json.loads(json_path.read_text(encoding="utf-8"))
        return data
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to read benchmark results: {e}")
