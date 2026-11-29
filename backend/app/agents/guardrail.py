import logging

from app.agents.step_log import record_step
from app.config import settings
from app.orchestrator.state import CrewlineState
from app.tools.input_guardrails import evaluate_input

logger = logging.getLogger("crewline.guardrail")


def guardrail_node(state: CrewlineState) -> CrewlineState:
    """Input guardrail: the first node. Blocks off-topic, harmful or injected requests."""
    if not settings.GUARDRAIL_ENABLED:
        state["guardrail"] = {"allowed": True, "method": "disabled", "checks": []}
        return state

    result = evaluate_input(state["task_description"], state.get("model_name"))
    state["guardrail"] = result.to_dict()

    if result.redacted_prompt:
        # Agents only ever see the redacted prompt; the original stays on the run record.
        state["task_description"] = result.redacted_prompt

    if result.allowed:
        logger.info(f"Guardrail passed task {state['task_id']} ({result.method}).")
        record_step(state, "guardrail", "completed", {
            "allowed": True,
            "category": result.category,
            "method": result.method,
            "checks": [c.__dict__ for c in result.checks],
            "redactions": result.redactions,
            "message": "Request passed the input guardrail.",
        })
        return state

    logger.warning(f"Guardrail blocked task {state['task_id']}: {result.reason}")
    state["status"] = "BLOCKED"
    state["error_message"] = f"Blocked by input guardrail: {result.reason}"
    record_step(state, "guardrail", "blocked", {
        "allowed": False,
        "category": result.category,
        "method": result.method,
        "reason": result.reason,
        "checks": [c.__dict__ for c in result.checks],
        "message": state["error_message"],
    })
    return state


def route_after_guardrail(state: CrewlineState) -> str:
    return "blocked" if state.get("status") == "BLOCKED" else "allowed"
