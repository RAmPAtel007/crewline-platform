import os
import logging
from typing import Optional, Any, Dict, List
from convex import ConvexClient
from dotenv import load_dotenv

# Ensure environment variables are loaded
load_dotenv()
from app.config import settings

logger = logging.getLogger("crewline.convex")


class ConvexService:
    def __init__(self, convex_url: Optional[str] = None):
        self.url = convex_url or settings.CONVEX_URL or os.getenv("CONVEX_URL", "")
        self.client = ConvexClient(self.url) if self.url else None

        # Flipped off if the deployment doesn't have runs:recordHeartbeats yet.
        self._heartbeats_supported = True

    def is_configured(self) -> bool:
        return bool(self.client and self.url)

    def record_heartbeats(self, run_ids: List[str], worker_id: str) -> bool:
        """Tell Convex these runs are still alive (used by the stale-run cron)."""
        if not self.is_configured() or not run_ids or not self._heartbeats_supported:
            return False
        try:
            self.client.mutation(
                "runs:recordHeartbeats",
                {"runIds": list(run_ids)[:100], "workerId": worker_id},
            )
            return True
        except Exception as e:
            if "Could not find public function" in str(e):
                self._heartbeats_supported = False
                logger.warning(
                    "This Convex deployment has no runs:recordHeartbeats function yet; "
                    "deploy the convex/ folder to enable stale-run detection in Convex. "
                    "Local heartbeats and the backend watchdog still work."
                )
            else:
                logger.warning(f"Convex record_heartbeats failed: {e}")
            return False

    def create_run(
        self,
        task_description: str,
        repo_url: str,
        target_type: str = "software",
        max_attempts: int = 3,
        model_name: str = "gemini-2.0-flash",
        session_id: Optional[str] = None,
        session_turn: Optional[int] = None,
        user_id: Optional[str] = None,
    ) -> Optional[str]:
        if not self.is_configured():
            logger.warning("ConvexClient is not configured. Running in local in-memory mode.")
            return None
        try:
            payload: Dict[str, Any] = {
                "taskDescription": task_description,
                "repoUrl": repo_url,
                "targetType": target_type,
                "maxAttempts": max_attempts,
                "modelName": model_name,
            }
            if session_id:
                payload["sessionId"] = session_id
            if session_turn is not None:
                payload["sessionTurn"] = session_turn
            if user_id:
                payload["userId"] = user_id

            run_id = self.client.mutation("runs:createRun", payload)
            return run_id
        except Exception as e:
            logger.error(f"Convex create_run failed: {e}")
            return None

    def update_run_status(
        self,
        run_id: str,
        status: str,
        attempts: Optional[int] = None,
        applied_patch: Optional[str] = None,
        test_output: Optional[str] = None,
        error_message: Optional[str] = None,
        total_cost: Optional[float] = None,
        total_tokens: Optional[int] = None,
        commit_sha: Optional[str] = None,
        task_streams: Optional[List[Dict[str, Any]]] = None,
        completed_at: Optional[str] = None,
    ) -> bool:
        if not self.is_configured() or not run_id:
            return False
        try:
            payload: Dict[str, Any] = {"runId": run_id, "status": status}
            if attempts is not None:
                payload["attempts"] = attempts
            if applied_patch is not None:
                payload["appliedPatch"] = applied_patch
            if test_output is not None:
                payload["testOutput"] = test_output
            if error_message is not None:
                payload["errorMessage"] = error_message
            if total_cost is not None:
                payload["totalCost"] = total_cost
            if total_tokens is not None:
                payload["totalTokens"] = total_tokens
            if commit_sha is not None:
                payload["commitSha"] = commit_sha
            if task_streams is not None:
                payload["taskStreams"] = task_streams
            if completed_at is not None:
                payload["completedAt"] = completed_at

            self.client.mutation("runs:updateRunStatus", payload)
            return True
        except Exception as e:
            logger.error(f"Convex update_run_status failed: {e}")
            return False

    def revert_session_to_turn(self, session_id: str, target_turn: int) -> Dict[str, Any]:
        """Prunes all runs, steps, and artifacts after target_turn for this session."""
        if not self.is_configured() or not session_id:
            return {"deletedRunsCount": 0}
        try:
            res = self.client.mutation(
                "runs:revertSessionToTurn",
                {
                    "sessionId": session_id,
                    "targetTurn": target_turn,
                },
            )
            return res or {"deletedRunsCount": 0}
        except Exception as e:
            logger.error(f"Convex revert_session_to_turn failed: {e}")
            return {"error": str(e), "deletedRunsCount": 0}

    def add_step(
        self,
        run_id: str,
        step_number: int,
        node_name: str,
        status: str,
        details: Dict[str, Any],
        timestamp: str,
    ) -> bool:
        if not self.is_configured() or not run_id:
            return False
        try:
            self.client.mutation(
                "steps:addStep",
                {
                    "runId": run_id,
                    "stepNumber": step_number,
                    "nodeName": node_name,
                    "status": status,
                    "details": details,
                    "timestamp": timestamp,
                },
            )
            return True
        except Exception as e:
            logger.error(f"Convex add_step failed: {e}")
            return False

    def list_runs(self) -> List[Dict[str, Any]]:
        if not self.is_configured():
            return []
        try:
            return self.client.query("runs:listRuns") or []
        except Exception as e:
            logger.error(f"Convex list_runs failed: {e}")
            return []

    def create_approval(self, run_id: str, reason: str, risk_level: str = "HIGH") -> bool:
        if not self.is_configured() or not run_id:
            return False
        try:
            self.client.mutation(
                "approvals:createApproval",
                {
                    "runId": run_id,
                    "reason": reason,
                    "riskLevel": risk_level,
                },
            )
            return True
        except Exception as e:
            logger.error(f"Convex create_approval failed: {e}")
            return False

    def resolve_approval(self, run_id: str, status: str) -> bool:
        if not self.is_configured() or not run_id:
            return False
        try:
            self.client.mutation(
                "approvals:resolveApproval",
                {
                    "runId": run_id,
                    "status": status,
                },
            )
            return True
        except Exception as e:
            logger.error(f"Convex resolve_approval failed: {e}")
            return False


# Global singleton instance
convex_service = ConvexService()
