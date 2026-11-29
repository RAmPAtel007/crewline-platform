"""Per-task LLM usage metering and an optional call budget.

Every Gemini client gets a callback that counts calls and tokens into the meter
of the task currently running on that thread. The runner opens the meter with
`track_usage(task_id)` around graph execution; LangGraph copies context into
its worker threads, so nodes running there still count against the right task.
"""
import contextvars
import threading
from contextlib import contextmanager
from typing import Any, Dict, Iterator, Optional

from langchain_core.callbacks import BaseCallbackHandler

from app.config import settings

_current_meter: contextvars.ContextVar[Optional["UsageMeter"]] = contextvars.ContextVar(
    "crewline_usage_meter", default=None
)
_meters: Dict[str, "UsageMeter"] = {}
_meters_lock = threading.Lock()


class UsageMeter:
    def __init__(self, task_id: str, initial: Optional[Dict[str, Any]] = None):
        initial = initial or {}
        self.task_id = task_id
        self.llm_calls = int(initial.get("llm_calls", 0))
        self.input_tokens = int(initial.get("input_tokens", 0))
        self.output_tokens = int(initial.get("output_tokens", 0))
        self.total_tokens = int(initial.get("total_tokens", 0))
        self._lock = threading.Lock()

    def add_call(self) -> None:
        with self._lock:
            self.llm_calls += 1

    def add_tokens(self, input_tokens: int, output_tokens: int, total_tokens: int) -> None:
        with self._lock:
            self.input_tokens += input_tokens
            self.output_tokens += output_tokens
            self.total_tokens += total_tokens or (input_tokens + output_tokens)

    def to_dict(self) -> Dict[str, Any]:
        limit = settings.MAX_LLM_CALLS_PER_TASK
        return {
            "llm_calls": self.llm_calls,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "total_tokens": self.total_tokens,
            "llm_call_budget": limit or None,
            "budget_exhausted": bool(limit and self.llm_calls >= limit),
        }


def get_meter(task_id: str, initial: Optional[Dict[str, Any]] = None) -> UsageMeter:
    """Return the task's meter, creating it (optionally seeded from saved usage)."""
    with _meters_lock:
        meter = _meters.get(task_id)
        if meter is None:
            meter = UsageMeter(task_id, initial)
            _meters[task_id] = meter
        return meter


def current_meter() -> Optional[UsageMeter]:
    return _current_meter.get()


@contextmanager
def track_usage(task_id: str, initial: Optional[Dict[str, Any]] = None) -> Iterator[UsageMeter]:
    """Count LLM calls made on this thread (and LangGraph's worker threads) against task_id."""
    meter = get_meter(task_id, initial)
    token = _current_meter.set(meter)
    try:
        yield meter
    finally:
        _current_meter.reset(token)
        with _meters_lock:
            _meters.pop(task_id, None)


def budget_exhausted(task_id: Optional[str]) -> bool:
    limit = settings.MAX_LLM_CALLS_PER_TASK
    if not limit or not task_id:
        return False
    with _meters_lock:
        meter = _meters.get(task_id)
    return bool(meter and meter.llm_calls >= limit)


def _usage_from_result(response: Any) -> Dict[str, int]:
    """Pull token counts out of a LangChain LLMResult."""
    try:
        message = response.generations[0][0].message
        usage = getattr(message, "usage_metadata", None) or {}
        if usage:
            return {
                "input": int(usage.get("input_tokens", 0) or 0),
                "output": int(usage.get("output_tokens", 0) or 0),
                "total": int(usage.get("total_tokens", 0) or 0),
            }
    except (AttributeError, IndexError, TypeError):
        pass
    llm_output = getattr(response, "llm_output", None) or {}
    usage = llm_output.get("usage_metadata") or llm_output.get("token_usage") or {}
    return {
        "input": int(usage.get("input_tokens", usage.get("prompt_tokens", 0)) or 0),
        "output": int(usage.get("output_tokens", usage.get("completion_tokens", 0)) or 0),
        "total": int(usage.get("total_tokens", 0) or 0),
    }


class UsageCallbackHandler(BaseCallbackHandler):
    """Counts calls and tokens into the current task's meter. Never raises."""

    def on_chat_model_start(self, serialized: Any, messages: Any, **kwargs: Any) -> None:
        meter = current_meter()
        if meter:
            meter.add_call()

    def on_llm_start(self, serialized: Any, prompts: Any, **kwargs: Any) -> None:
        meter = current_meter()
        if meter:
            meter.add_call()

    def on_llm_end(self, response: Any, **kwargs: Any) -> None:
        meter = current_meter()
        if meter:
            usage = _usage_from_result(response)
            meter.add_tokens(usage["input"], usage["output"], usage["total"])


USAGE_HANDLER = UsageCallbackHandler()
