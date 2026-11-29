import logging
from datetime import datetime, timezone
from app.orchestrator.state import CrewlineState
from app.tools.approval_evaluator import evaluate_patch_risk
from app.db.convex_client import convex_service
from app.config import settings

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

    # Check if remote push is commanded in task description
    desc_lower = task_desc.lower()
    push_requested = any(k in desc_lower for k in [
        "push", "git push", "commit and push", "open pr", "pull request", "publish to github", "push this code", "push the code"
    ])
    if not needs_approval and push_requested:
        needs_approval = True
        reason = "Ready to push verified code to remote repository. Choose whether to push to 'main' branch or specify a custom branch name."

    # Review mode: the user asked to see every change, or a revision they requested is ready.
    risk_level = "HIGH"
    revision = int(state.get("revision_count") or 0)
    if not needs_approval and state.get("require_approval") and current_diff.strip():
        needs_approval = True
        risk_level = "REVIEW"
        reason = (
            f"Revision {revision} is ready for review. Approve to apply and test it, or request more changes."
            if revision
            else "Review requested: approve to apply and test this change, or request changes."
        )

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
                "risk_level": risk_level,
                "reason": reason,
                "diff_preview": current_diff[:300],
                "revision": revision,
                "feedback_history": state.get("feedback_history") or [],
                "can_request_changes": revision < settings.MAX_REVISIONS,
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
                risk_level=risk_level,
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
