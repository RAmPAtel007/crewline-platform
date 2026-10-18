import logging
from datetime import datetime, timezone
from app.orchestrator.state import CrewlineState
from app.tools.security_scanner import scan_diff_security
from app.db.convex_client import convex_service

logger = logging.getLogger("crewline.reviewer")


def reviewer_node(state: CrewlineState) -> CrewlineState:
    """
    Reviewer & Security Scanner Agent.
    Inspects generated code patch for leaked secrets, dangerous function calls,
    and syntax errors before human approval or test execution.
    """
    diff_patch = state.get("current_diff", "")
    file_context = state.get("file_context", {})
    convex_run_id = state.get("convex_run_id")
    steps = state.get("steps", [])

    logger.info(f"Reviewer Agent executing security scan for task {state['task_id']}")

    report = scan_diff_security(diff_patch, file_context)
    state["review_report"] = report

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()

    step_record = {
        "step_number": step_number,
        "node": "reviewer",
        "status": "completed" if report["passed"] else "failed",
        "details": {
            "passed": report["passed"],
            "risk_level": report["risk_level"],
            "score": report["score"],
            "issues_count": len(report["issues"]),
            "warnings_count": len(report["warnings"]),
            "issues": report["issues"][:5],
            "warnings": report["warnings"][:5],
        },
        "timestamp": timestamp,
    }
    steps.append(step_record)
    state["steps"] = steps

    # Sync step with Convex
    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=step_number,
            node_name="reviewer",
            status=step_record["status"],
            details=step_record["details"],
            timestamp=timestamp,
        )

    if report["passed"]:
        logger.info(f"Reviewer passed: Score {report['score']}/100 ({report['risk_level']})")
    else:
        logger.warning(
            f"Reviewer flagged issues: Risk {report['risk_level']}, "
            f"{len(report['issues'])} issue(s) detected."
        )

    return state
