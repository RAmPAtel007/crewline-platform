import json
import time
import shutil
import logging
import tempfile
from pathlib import Path
from dataclasses import dataclass, asdict
from typing import List, Dict, Any, Optional

from app.benchmarks.definitions import BenchmarkTask, BENCHMARK_SUITE
from app.schemas.task import TaskRequest, TaskResponse
from app.orchestrator.runner import execute_task_sync

logger = logging.getLogger("crewline.benchmarks")


@dataclass
class BenchmarkTaskResult:
    task_id: str
    name: str
    category: str
    status: str
    passed: bool
    attempts: int
    duration_sec: float
    security_score: int
    security_risk: str
    error_message: Optional[str] = None


@dataclass
class BenchmarkSuiteResult:
    total_tasks: int
    passed_tasks: int
    failed_tasks: int
    pass_rate_pct: float
    pass_rate_at_1_pct: float
    avg_attempts: float
    avg_duration_sec: float
    avg_security_score: float
    task_results: List[BenchmarkTaskResult]
    timestamp: str

    def to_markdown_table(self) -> str:
        """Generates a GitHub-flavored Markdown scorecard table."""
        lines = [
            "# 📊 Crewline Benchmark Evaluation Scorecard",
            "",
            f"**Evaluation Date:** `{self.timestamp}`  ",
            f"**Overall Pass Rate:** `{self.pass_rate_pct:.1f}%` ({self.passed_tasks}/{self.total_tasks} Tasks Solved)  ",
            f"**First-Try Pass Rate (@ Attempt 1):** `{self.pass_rate_at_1_pct:.1f}%`  ",
            f"**Average Attempts:** `{self.avg_attempts:.2f}`  ",
            f"**Average Time to Solve:** `{self.avg_duration_sec:.2f}s`  ",
            f"**Average Security Score:** `{self.avg_security_score:.1f}/100`  ",
            "",
            "## 🧪 Task Breakdown",
            "",
            "| Task ID | Benchmark Name | Category | Status | Attempts | Duration (s) | Security Score | Result |",
            "| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: |",
        ]

        for r in self.task_results:
            icon = "✅ Pass" if r.passed else "❌ Fail"
            lines.append(
                f"| `{r.task_id}` | {r.name} | {r.category} | `{r.status}` | {r.attempts} | {r.duration_sec:.2f}s | {r.security_score}/100 ({r.security_risk}) | {icon} |"
            )

        lines.extend([
            "",
            "---",
            "*Generated automatically by Crewline Benchmark Evaluation Engine.*",
        ])
        return "\n".join(lines)


def run_benchmark_task(task: BenchmarkTask, workspace_root: Optional[Path] = None) -> BenchmarkTaskResult:
    """Executes a single benchmark task in an isolated temporary git workspace."""
    root = workspace_root or Path(__file__).resolve().parent.parent.parent.parent
    task_dir = root / task.relative_path

    if not task_dir.exists():
        raise FileNotFoundError(f"Benchmark task directory not found: {task_dir}")

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_dir = Path(tmpdir) / task.id
        shutil.copytree(task_dir, dest_dir)

        req = TaskRequest(
            repo_path_or_url=str(dest_dir),
            task_description=task.prompt,
            target_type="software",
            max_attempts=task.max_attempts,
            background=False,
        )

        t0 = time.perf_counter()
        resp: TaskResponse = execute_task_sync(req)
        duration = round(time.perf_counter() - t0, 2)

        passed = resp.status == "SUCCESS"
        sec_report = resp.review_report or {}
        sec_score = sec_report.get("score", 100)
        sec_risk = sec_report.get("risk_level", "SAFE")

        return BenchmarkTaskResult(
            task_id=task.id,
            name=task.name,
            category=task.category,
            status=resp.status,
            passed=passed,
            attempts=resp.attempts,
            duration_sec=duration,
            security_score=sec_score,
            security_risk=sec_risk,
            error_message=resp.error_message,
        )


def run_benchmark_suite(
    tasks: Optional[List[BenchmarkTask]] = None,
    save_reports: bool = True,
    workspace_root: Optional[Path] = None,
) -> BenchmarkSuiteResult:
    """Runs a suite of benchmark tasks, aggregates metrics, and optionally exports reports."""
    suite = tasks or BENCHMARK_SUITE
    results: List[BenchmarkTaskResult] = []

    for task in suite:
        logger.info(f"Running benchmark task: {task.name} ({task.id})...")
        res = run_benchmark_task(task, workspace_root=workspace_root)
        results.append(res)

    total = len(results)
    passed = sum(1 for r in results if r.passed)
    failed = total - passed
    pass_rate = (passed / total * 100.0) if total > 0 else 0.0
    pass_at_1 = (sum(1 for r in results if r.passed and r.attempts == 1) / total * 100.0) if total > 0 else 0.0
    avg_attempts = round(sum(r.attempts for r in results) / total, 2) if total > 0 else 0.0
    avg_duration = round(sum(r.duration_sec for r in results) / total, 2) if total > 0 else 0.0
    avg_sec = round(sum(r.security_score for r in results) / total, 1) if total > 0 else 100.0

    from datetime import datetime, timezone
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")

    suite_result = BenchmarkSuiteResult(
        total_tasks=total,
        passed_tasks=passed,
        failed_tasks=failed,
        pass_rate_pct=pass_rate,
        pass_rate_at_1_pct=pass_at_1,
        avg_attempts=avg_attempts,
        avg_duration_sec=avg_duration,
        avg_security_score=avg_sec,
        task_results=results,
        timestamp=now_iso,
    )

    if save_reports:
        root = workspace_root or Path(__file__).resolve().parent.parent.parent.parent
        benchmarks_dir = root / "benchmarks"
        benchmarks_dir.mkdir(exist_ok=True)

        # 1. Save Markdown Report
        md_content = suite_result.to_markdown_table()
        (benchmarks_dir / "BENCHMARK_RESULTS.md").write_text(md_content, encoding="utf-8")

        # 2. Save JSON Report
        json_data = {
            "summary": {
                "total_tasks": total,
                "passed_tasks": passed,
                "failed_tasks": failed,
                "pass_rate_pct": pass_rate,
                "pass_rate_at_1_pct": pass_at_1,
                "avg_attempts": avg_attempts,
                "avg_duration_sec": avg_duration,
                "avg_security_score": avg_sec,
                "timestamp": now_iso,
            },
            "tasks": [asdict(r) for r in results],
        }
        (benchmarks_dir / "benchmark_results.json").write_text(
            json.dumps(json_data, indent=2), encoding="utf-8"
        )

    return suite_result
