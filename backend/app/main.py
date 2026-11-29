import logging
from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.routes_tasks import router as tasks_router
from app.api.routes_benchmarks import router as benchmarks_router
from app.api.routes_git import router as git_router
from app.api.routes_codebase import router as codebase_router
from app.api.routes_mcp import router as mcp_router
from app.db.convex_client import convex_service
from app.tools.mcp_client import get_mcp_registry
from app.orchestrator.store import get_store
from app.orchestrator.worker import get_worker_pool

# Configure root logger
logging.basicConfig(
    level=logging.INFO if settings.DEBUG else logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Open the durable store and start workers + watchdog. On a restart the
    # watchdog's first sweeps recover jobs and tasks the previous process left.
    get_store()
    pool = get_worker_pool()
    if settings.EMBEDDED_WORKERS:
        pool.start()
    yield
    pool.stop()


app = FastAPI(
    title=settings.APP_NAME,
    description="Autonomous Multi-Agent Software Engineering & Hardware-in-the-Loop Platform",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

# CORS configuration for Next.js web dashboard
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Attach API endpoints
app.include_router(tasks_router)
app.include_router(benchmarks_router)
app.include_router(git_router)
app.include_router(codebase_router)
app.include_router(mcp_router)


@app.get("/health", tags=["System"])
def health_check():
    """System health check and runtime configuration status."""
    features = [
        "supervisor_agent",
        "durable_job_queue",
        "human_in_the_loop",
        "hitl_request_changes",
        "run_reports",
        "llm_usage_tracking",
    ]
    if settings.GUARDRAIL_ENABLED:
        features.append("input_guardrail")
    if settings.MCP_ENABLED:
        features.append("mcp_research_agent")
    if settings.MAX_LLM_CALLS_PER_TASK:
        features.append("llm_call_budget")
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "version": "0.1.0",
        "default_model": settings.DEFAULT_MODEL,
        "convex_configured": convex_service.is_configured(),
        "mock_llm": settings.MOCK_LLM or not bool(settings.GEMINI_API_KEY),
        "features": features,
        "mcp": get_mcp_registry().summary(),
        "workers": get_worker_pool().status(),
        "queue": get_store().job_stats(),
        "state_db": get_store().path,
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
