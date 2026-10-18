import logging
from datetime import datetime, timezone
from app.orchestrator.state import CrewlineState
from app.tools.approval_evaluator import evaluate_patch_risk
from app.db.convex_client import convex_service

logger = logging.getLogger("crewline.approval")


def approval_node(state: CrewlineState) -> CrewlineState:
    """
    Evaluates generated patch for high-risk actions (e.g. unexpected file overwrites
    or non-explicit file deletions). Halts flow if human approval is required.
    """
    task_desc = state["task_description"]
    current_diff = state.get("current_diff", "")
    file_context = state.get("file_context", {})
    convex_run_id = state.get("convex_run_id")
    steps = state.get("steps", [])

    needs_approval, reason = evaluate_patch_risk(
        task_description=task_desc,
        diff_patch=current_diff,
        repo_files=file_context,
    )

    # Check for security scanner alerts from reviewer
    review_report = state.get("review_report") or {}
    if not needs_approval and review_report.get("risk_level") in ("CRITICAL", "HIGH"):
        top_issue = review_report.get("issues", [{}])[0].get("message", "Security vulnerability detected in generated patch")
        needs_approval = True
        reason = f"Security Alert: {top_issue}"

    if needs_approval:
        logger.warning(f"Task {state['task_id']} requires human approval: {reason}")
        state["status"] = "WAITING_APPROVAL"
        state["approval_required"] = True
        state["approval_reason"] = reason
        state["error_message"] = reason

        step_number = len(steps) + 1
        timestamp = datetime.now(timezone.utc).isoformat()
        step_record = {
            "step_number": step_number,
            "node": "approval_gate",
            "status": "waiting",
            "details": {
                "risk_level": "HIGH",
                "reason": reason,
                "diff_preview": current_diff[:300],
            },
            "timestamp": timestamp,
        }
        steps.append(step_record)
        state["steps"] = steps

        # Sync with Convex
        if convex_run_id:
            convex_service.update_run_status(
                run_id=convex_run_id,
                status="WAITING_APPROVAL",
                applied_patch=current_diff,
                error_message=reason,
            )
            convex_service.create_approval(
                run_id=convex_run_id,
                reason=reason,
                risk_level="HIGH",
            )
            convex_service.add_step(
                run_id=convex_run_id,
                step_number=step_number,
                node_name="approval_gate",
                status="waiting",
                details=step_record["details"],
                timestamp=timestamp,
            )
    else:
        state["approval_required"] = False
        state["approval_reason"] = None

    return state
