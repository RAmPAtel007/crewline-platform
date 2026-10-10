import sys
import argparse
from pathlib import Path

# Ensure UTF-8 output encoding for Windows terminal
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8")

# Add backend directory to sys.path
backend_path = Path(__file__).resolve().parent / "backend"
sys.path.insert(0, str(backend_path))

from app.schemas.task import TaskRequest
from app.orchestrator.runner import execute_task_sync
from rich.console import Console

console = Console(force_terminal=True)


def main():
    parser = argparse.ArgumentParser(description="Crewline Autonomous Multi-Agent Engineering Engine")
    parser.add_argument("--repo", "-r", type=str, default="toy_repos/math_calculator", help="Target repository directory path")
    parser.add_argument("--task", "-t", type=str, default="Fix the divide function in calc.py to properly divide a by b and raise ValueError('Cannot divide by zero') when b == 0.", help="Task / bug description")
    parser.add_argument("--target", type=str, default="software", choices=["software", "esp32"], help="Execution target type")
    parser.add_argument("--attempts", "-a", type=int, default=3, help="Max retry attempts")
    parser.add_argument("--model", "-m", type=str, default=None, help="Gemini model name")

    args = parser.parse_args()

    repo_path = Path(args.repo).resolve()
    if not repo_path.exists():
        console.print(f"[bold red]Error:[/bold red] Repository path '{args.repo}' does not exist.")
        sys.exit(1)

    req = TaskRequest(
        repo_path_or_url=str(repo_path),
        task_description=args.task,
        target_type=args.target,
        max_attempts=args.attempts,
        model_name=args.model,
    )

    result = execute_task_sync(req)

    if result.status == "SUCCESS":
        console.print(f"\n[bold green]✅ Task {result.task_id} completed successfully in {result.attempts} attempt(s).[/bold green]")
        if result.applied_patch:
            console.print("\n[bold cyan]Applied Patch:[/bold cyan]")
            console.print(result.applied_patch)
        sys.exit(0)
    else:
        console.print(f"\n[bold red]❌ Task {result.task_id} ended with status: {result.status}[/bold red]")
        if result.error_message:
            console.print(f"Error: {result.error_message}")
        sys.exit(1)


if __name__ == "__main__":
    main()
