from typing import Optional
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Google Gemini API
    GEMINI_API_KEY: Optional[str] = None
    DEFAULT_MODEL: str = "gemini-2.5-flash"
    PLANNER_MODEL: str = "gemini-2.5-flash"
    CODER_MODEL: str = "gemini-2.5-flash"
    REVIEWER_MODEL: str = "gemini-2.5-flash"

    # Mock mode for testing without API keys
    MOCK_LLM: bool = False

    # Server Settings
    APP_NAME: str = "Crewline"
    HOST: str = "127.0.0.1"
    PORT: int = 8000
    DEBUG: bool = True

    # Database (Convex Cloud)
    CONVEX_URL: Optional[str] = None
    CONVEX_DEPLOY_KEY: Optional[str] = None

    # Message Queue (Redis)
    REDIS_URL: str = "redis://localhost:6379/0"

    # Langfuse Observability
    LANGFUSE_PUBLIC_KEY: Optional[str] = None
    LANGFUSE_SECRET_KEY: Optional[str] = None
    LANGFUSE_HOST: str = "https://cloud.langfuse.com"

    # Hardware (ESP32)
    ESP32_PORT: str = "COM3"
    ESP32_BAUD: int = 115200

    # GitHub Remote & PR Integration
    GITHUB_TOKEN: Optional[str] = None

    # Docker Sandbox Settings
    USE_DOCKER_SANDBOX: bool = True
    DOCKER_IMAGE: str = "python:3.12-slim"
    DOCKER_MEMORY_LIMIT: str = "512m"
    DOCKER_CPU_LIMIT: str = "1.0"
    DOCKER_TIMEOUT_SECONDS: int = 45

    # Durable task store (SQLite). Holds tasks, agent state, sessions, stop
    # requests and the job queue so they survive backend restarts.
    # Default: %LOCALAPPDATA%\Crewline\<id>\crewline.db, outside the repo,
    # because synced folders (OneDrive etc.) can corrupt a live database.
    STATE_DB_PATH: Optional[str] = None

    # Worker pool: background tasks are queued and executed by these workers.
    EMBEDDED_WORKERS: bool = True        # run workers inside the API process
    WORKER_CONCURRENCY: int = 2          # max tasks running at once (one per repo)
    JOB_MAX_RETRIES: int = 1             # re-runs after a worker dies mid-task

    # Liveness: heartbeats and the watchdog that handles dead or hung tasks.
    HEARTBEAT_INTERVAL_SECONDS: int = 10
    HEARTBEAT_STALE_SECONDS: int = 90    # no heartbeat this long = worker is dead
    TASK_TIMEOUT_SECONDS: int = 1800     # running longer than this = hung
    WATCHDOG_INTERVAL_SECONDS: int = 15
    CONVEX_HEARTBEAT_INTERVAL_SECONDS: int = 30

    # Input guardrail: screens every request before any agent runs.
    GUARDRAIL_ENABLED: bool = True
    GUARDRAIL_LLM_CHECK: bool = True        # also ask Gemini whether the request is in scope
    GUARDRAIL_REDACT_SECRETS: bool = True   # strip keys/tokens from the prompt agents see
    GUARDRAIL_MAX_PROMPT_CHARS: int = 20000

    # Human-in-the-loop review
    MAX_REVISIONS: int = 3                  # "request changes" rounds allowed per task

    # LLM budget: 0 means unlimited. When a task reaches the limit, the
    # coder/tester retry loop stops and the task rolls back.
    MAX_LLM_CALLS_PER_TASK: int = 0

    # MCP (Model Context Protocol) tools for the research agent.
    # Server list lives in a JSON file; see backend/mcp_servers.json.
    MCP_ENABLED: bool = True
    MCP_CONFIG_PATH: Optional[str] = None   # default: backend/mcp_servers.json
    MCP_TOOL_TIMEOUT_SECONDS: int = 30
    MCP_RESEARCH_MAX_TOOL_CALLS: int = 4
    # Folders Crewline's own MCP server may read (os.pathsep-separated).
    # Default: the folder that contains the Crewline checkout.
    MCP_ALLOWED_ROOTS: Optional[str] = None
    CREWLINE_API_URL: str = "http://127.0.0.1:8000"

    model_config = SettingsConfigDict(
        env_file=["backend/.env", ".env"],
        env_file_encoding="utf-8",
        extra="ignore"
    )


settings = Settings()
