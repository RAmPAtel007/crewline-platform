from typing import TypedDict, Optional, Dict, List, Any


class CrewlineState(TypedDict):
    task_id: str
    convex_run_id: Optional[str]
    repo_path: str
    task_description: str
    target_type: str  # "software" | "esp32"
    model_name: str
    initial_commit: str
    file_context: Dict[str, str]
    attempts: int
    max_attempts: int
    status: str  # 'PENDING', 'RUNNING', 'SUCCESS', 'FAILED', 'ROLLED_BACK', 'WAITING_APPROVAL'
    current_diff: str
    patch_error: Optional[str]
    test_passed: bool
    test_output: str
    history: List[str]
    steps: List[Dict[str, Any]]
    plan: Optional[str]
    approval_required: bool
    approval_reason: Optional[str]
    review_report: Optional[Dict[str, Any]]
    error_message: Optional[str]
    subagents: Optional[List[Dict[str, Any]]]
    subagent_artifacts: Optional[Dict[str, Any]]
    is_multi_agent: Optional[bool]
    codebase_index: Optional[Dict[str, Any]]
    session_id: Optional[str]
    session_turn: int
    conversation_history: List[Dict[str, str]]
    task_archetype: Optional[str]  # "content" | "software_fullstack" | "bugfix" | "workspace_management"
    requires_testing: Optional[bool]
    requires_review: Optional[bool]
    task_streams: Optional[List[Dict[str, Any]]]
    # Input guardrail verdict (see app.agents.guardrail)
    guardrail: Optional[Dict[str, Any]]
    # Human-in-the-loop review
    require_approval: Optional[bool]          # pause for review before applying any change
    human_feedback: Optional[str]             # latest "request changes" feedback
    feedback_history: Optional[List[Dict[str, Any]]]
    revision_count: Optional[int]
    # MCP research agent output
    research: Optional[Dict[str, Any]]
    research_notes: Optional[str]
    # LLM usage (calls/tokens) carried across resumes and revisions
    usage: Optional[Dict[str, Any]]
