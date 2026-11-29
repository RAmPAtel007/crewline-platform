import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.concurrency import run_in_threadpool

from app.tools.mcp_client import get_mcp_registry

logger = logging.getLogger("crewline.api.mcp")
router = APIRouter(prefix="/api/mcp", tags=["MCP"])


@router.get("/servers")
async def list_mcp_servers(refresh: bool = Query(False, description="Probe servers now instead of using the 60s cache")):
    """Configured MCP servers with their health and the tools each one offers."""
    registry = get_mcp_registry()
    try:
        servers = await run_in_threadpool(registry.list_servers, refresh)
    except Exception as e:
        logger.error(f"MCP server probe failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))
    return {**registry.summary(), "servers": servers}
