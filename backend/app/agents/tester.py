import sys
import subprocess
import logging
from datetime import datetime, timezone
from pathlib import Path

from app.orchestrator.state import CrewlineState
from app.db.convex_client import convex_service

logger = logging.getLogger("crewline.tester")


def tester_node(state: CrewlineState) -> CrewlineState:
    """Tester agent node that executes pytest against the target repository."""
    repo_path = state["repo_path"]
    attempts = state.get("attempts", 1)
    history = state.get("history", [])
    steps = state.get("steps", [])
    patch_error = state.get("patch_error")
    convex_run_id = state.get("convex_run_id")

    logger.info(f"Tester Agent executing for task {state['task_id']}")

    # If coder failed to apply the patch, tests fail by default
    if patch_error:
        test_passed = False
        test_output = f"Tests skipped because patch failed to apply: {patch_error}"
    else:
        try:
            cmd = [sys.executable, "-m", "pytest", "-v", "--tb=short"]
            proc = subprocess.run(
                cmd,
                cwd=str(Path(repo_path).resolve()),
                capture_output=True,
                text=True,
                timeout=45
            )
            test_output = (proc.stdout + "\n" + proc.stderr).strip()
            test_passed = (proc.returncode == 0)
        except subprocess.TimeoutExpired:
            test_passed = False
            test_output = "Test execution timed out after 45 seconds."
        except Exception as e:
            test_passed = False
            test_output = f"Test execution encountered system error: {str(e)}"

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()
    step_record = {
        "step_number": step_number,
        "node": "tester",
        "status": "completed" if test_passed else "failed",
        "details": {
            "test_passed": test_passed,
            "test_output_snippet": test_output[:1000] if test_output else ""
        },
        "timestamp": timestamp
    }
    steps.append(step_record)

    # Sync step with Convex
    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=step_number,
            node_name="tester",
            status=step_record["status"],
            details=step_record["details"],
            timestamp=timestamp
        )

    state["test_passed"] = test_passed
    state["test_output"] = test_output
    state["steps"] = steps

    if not test_passed:
        history.append(f"Attempt {attempts} Test Failures:\n{test_output}")
        state["history"] = history

    return state
