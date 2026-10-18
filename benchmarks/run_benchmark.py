import sys
import argparse
from pathlib import Path

# Add backend directory to sys.path
root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir / "backend"))

from rich.console import Console
from rich.table import Table
from rich.panel import Panel
from app.benchmarks.definitions import BENCHMARK_SUITE
from app.benchmarks.evaluator import run_benchmark_suite, run_benchmark_task
from app.config import settings

console = Console()


def main():
    parser = argparse.ArgumentParser(description="Crewline Autonomous Benchmark Evaluator")
    parser.add_argument("--task", type=str, default=None, help="Run a specific task by ID")
    parser.add_argument("--mock", action="store_true", help="Force MOCK_LLM mode for fast offline testing")
    args = parser.parse_args()

    if args.mock:
        settings.MOCK_LLM = True

    console.rule("[bold cyan]🏁 Crewline Autonomous Benchmark Evaluation[/bold cyan]")
    console.print(f"[bold]Target Suite:[/bold] {len(BENCHMARK_SUITE)} Standardized Tasks")
    console.print(f"[bold]LLM Mode:[/bold] {'Mock LLM' if settings.MOCK_LLM else settings.DEFAULT_MODEL}\n")

    tasks_to_run = BENCHMARK_SUITE
    if args.task:
        tasks_to_run = [t for t in BENCHMARK_SUITE if t.id == args.task]
        if not tasks_to_run:
            console.print(f"[bold red]Task '{args.task}' not found in suite![/bold red]")
            sys.exit(1)

    with console.status("[bold green]Executing autonomous agent benchmark tasks...[/bold green]", spinner="dots"):
        result = run_benchmark_suite(tasks=tasks_to_run, save_reports=True, workspace_root=root_dir)

    # Render Summary Table
    table = Table(title="🏆 Benchmark Evaluation Scorecard", header_style="bold magenta")
    table.add_column("Task ID", style="cyan", no_wrap=True)
    table.add_column("Benchmark Name", style="white")
    table.add_column("Category", style="dim")
    table.add_column("Status", justify="center")
    table.add_column("Attempts", justify="center")
    table.add_column("Time (s)", justify="right")
    table.add_column("Security", justify="center")
    table.add_column("Result", justify="center")

    for r in result.task_results:
        status_style = "green" if r.passed else "red"
        status_text = f"[{status_style}]{r.status}[/{status_style}]"
        result_text = "[bold green]✔ PASS[/bold green]" if r.passed else "[bold red]✖ FAIL[/bold red]"
        sec_text = f"{r.security_score} ({r.security_risk})"

        table.add_row(
            r.task_id,
            r.name,
            r.category,
            status_text,
            str(r.attempts),
            f"{r.duration_sec:.2f}",
            sec_text,
            result_text,
        )

    console.print(table)
    console.print()

    # Metrics Summary Panel
    summary_text = (
        f"[bold]Total Tasks:[/bold] {result.total_tasks}\n"
        f"[bold]Solved:[/bold] [green]{result.passed_tasks}[/green] / [red]{result.failed_tasks}[/red]\n"
        f"[bold]Pass Rate:[/bold] [bold cyan]{result.pass_rate_pct:.1f}%[/bold cyan]\n"
        f"[bold]First-Try Pass Rate (@1):[/bold] [bold cyan]{result.pass_rate_at_1_pct:.1f}%[/bold cyan]\n"
        f"[bold]Avg Attempts:[/bold] {result.avg_attempts:.2f}\n"
        f"[bold]Avg Time to Solve:[/bold] {result.avg_duration_sec:.2f}s\n"
        f"[bold]Avg Security Score:[/bold] {result.avg_security_score:.1f}/100\n\n"
        f"[dim]Reports saved to benchmarks/BENCHMARK_RESULTS.md and benchmarks/benchmark_results.json[/dim]"
    )

    console.print(Panel(summary_text, title="📊 Aggregate Metrics", border_style="cyan"))


if __name__ == "__main__":
    main()
