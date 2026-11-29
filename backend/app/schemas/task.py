from typing import Optional, Any, Dict, List
from datetime import datetime, timezone
from pydantic import BaseModel, Field


class StepRecord(BaseModel):
    step_number: int
    node: str
    status: str  # 'running', 'completed', 'failed'
    details: Dict[str, Any] = Field(default_factory=dict)
    timestamp: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())


class TaskRequest(BaseModel):
    repo_path_or_url: str = Field(..., description="Local directory path or git URL to the target repository")
    task_description: str = Field(..., description="Description of the bug to fix or feature to implement")
    target_type: str = Field(default="software", description="'software' for Docker/pytest or 'esp32' for embedded firmware")
    max_attempts: int = Field(default=3, ge=1, le=10, description="Max retry attempts for the coder-tester loop")
    model_name: Optional[str] = Field(default=None, description="Gemini model identifier (e.g. gemini-2.0-flash)")
    background: bool = Field(default=True, description="Whether to execute the task asynchronously in the background")
    session_id: Optional[str] = Field(default=None, description="Workspace session ID to maintain continuous context across multiple turns")
    user_id: Optional[str] = Field(default=None, description="Convex User ID for user-scoped ownership")
    require_approval: bool = Field(default=False, description="Pause for human review before any generated change is applied and tested")


class ReviseRequest(BaseModel):
    feedback: str = Field(..., min_length=3, max_length=4000, description="What the reviewer wants changed in the proposed patch")


class StopTaskRequest(BaseModel):
    task_id: Optional[str] = Field(default=None, description="Task ID to cancel")
    convex_run_id: Optional[str] = Field(default=None, description="Convex Run ID")
    session_id: Optional[str] = Field(default=None, description="Session ID")
    repo_path: Optional[str] = Field(default=None, description="Repository path to rollback uncommitted changes if needed")


class TaskResponse(BaseModel):
    task_id: str
    convex_run_id: Optional[str] = None
    session_id: Optional[str] = None
    status: str  # 'PENDING', 'RUNNING', 'SUCCESS', 'FAILED', 'ROLLED_BACK', 'WAITING_APPROVAL'
    repo_path: str
    task_description: str
    target_type: str = "software"
    attempts: int
    max_attempts: int
    applied_patch: Optional[str] = None
    test_output: Optional[str] = None
    steps: List[StepRecord] = Field(default_factory=list)
    approval_required: bool = False
    approval_reason: Optional[str] = None
    review_report: Optional[Dict[str, Any]] = None
    created_at: str = Field(default_factory=lambda: datetime.now(timezone.utc).isoformat())
    completed_at: Optional[str] = None
    error_message: Optional[str] = None
    subagents: Optional[List[Dict[str, Any]]] = None
    task_streams: Optional[List[Dict[str, Any]]] = None
    # 'BLOCKED' status = rejected by the input guardrail before any agent ran
    guardrail: Optional[Dict[str, Any]] = None
    require_approval: bool = False
    revision_count: int = 0
    feedback_history: List[Dict[str, Any]] = Field(default_factory=list)
    research: Optional[Dict[str, Any]] = None
    usage: Optional[Dict[str, Any]] = None
    report: Optional[str] = None  # markdown run report
