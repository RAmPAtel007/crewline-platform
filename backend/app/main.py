import logging
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.config import settings
from app.api.routes_tasks import router as tasks_router
from app.api.routes_benchmarks import router as benchmarks_router
from app.api.routes_git import router as git_router
from app.api.routes_codebase import router as codebase_router
from app.db.convex_client import convex_service

# Configure root logger
logging.basicConfig(
    level=logging.INFO if settings.DEBUG else logging.WARNING,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)

app = FastAPI(
    title=settings.APP_NAME,
    description="Autonomous Multi-Agent Software Engineering & Hardware-in-the-Loop Platform",
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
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


@app.get("/health", tags=["System"])
def health_check():
    """System health check and runtime configuration status."""
    return {
        "status": "online",
        "app": settings.APP_NAME,
        "version": "0.1.0",
        "default_model": settings.DEFAULT_MODEL,
        "convex_configured": convex_service.is_configured(),
        "mock_llm": settings.MOCK_LLM or not bool(settings.GEMINI_API_KEY),
    }


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app.main:app", host=settings.HOST, port=settings.PORT, reload=settings.DEBUG)
