"""Shared helper for recording a pipeline step locally and in Convex."""
from datetime import datetime, timezone
from typing import Any, Dict

from app.db.convex_client import convex_service
from app.orchestrator.state import CrewlineState


def record_step(state: CrewlineState, node: str, status: str, details: Dict[str, Any]) -> Dict[str, Any]:
    """Append a step to state["steps"] and stream it to Convex. Returns the step record."""
    steps = state.get("steps") or []
    record = {
        "step_number": len(steps) + 1,
        "node": node,
        "status": status,
        "details": details,
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }
    steps.append(record)
    state["steps"] = steps

    run_id = state.get("convex_run_id")
    if run_id:
        convex_service.add_step(
            run_id=run_id,
            step_number=record["step_number"],
            node_name=node,
            status=status,
            details=details,
            timestamp=record["timestamp"],
        )
    return record
