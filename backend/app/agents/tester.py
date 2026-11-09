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

    runtime_mode = "none"
    # If coder failed to apply the patch, tests fail by default
    if patch_error:
        test_passed = False
        test_output = f"Tests skipped because patch failed to apply: {patch_error}"
    else:
        path_obj = Path(repo_path).resolve()
        from app.tools.git_tools import IGNORED_DIRS
        test_files = list(path_obj.rglob("test_*.py")) + list(path_obj.rglob("*_test.py"))
        test_files = [f for f in test_files if not any(part in IGNORED_DIRS for part in f.parts)]

        if not test_files:
            from app.tools.git_tools import get_git_diff
            current_diff = get_git_diff(repo_path)
            is_wipe = state.get("task_archetype") == "workspace_management"

            proc_status = subprocess.run(
                ["git", "status", "--porcelain"],
                cwd=str(path_obj),
                capture_output=True,
                text=True,
            )
            has_changes = bool(current_diff.strip() or proc_status.stdout.strip())

            if not has_changes and not is_wipe:
                logger.warning("No test suite detected and no files were created or modified on disk. Failing verification.")
                test_passed = False
                test_output = "Execution verification failed: No files were created, modified, or patched on disk."
                runtime_mode = "verification_failed"
            else:
                logger.info("No pytest test suite found in target repository. Patch changes verified on disk.")
                test_passed = True
                test_output = "No automated test suite detected. Patch applied and verified successfully."
                runtime_mode = "verified_clean"
        else:
            from app.tools.docker_sandbox import run_sandboxed_tests
            test_passed, test_output, runtime_mode = run_sandboxed_tests(repo_path)

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()
    step_record = {
        "step_number": step_number,
        "node": "tester",
        "status": "completed" if test_passed else "failed",
        "details": {
            "test_passed": test_passed,
            "runtime_mode": runtime_mode,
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
