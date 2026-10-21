import logging
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, HTTPException, Query

from app.tools.codebase_intelligence import CodebaseIntelligence

logger = logging.getLogger("crewline.api.codebase")
router = APIRouter(prefix="/api/codebase", tags=["Codebase Intelligence"])


@router.get("/tree")
def get_codebase_tree(
    repo_path: str = Query(..., description="Local path to repository"),
    max_depth: int = Query(4, ge=1, le=10, description="Max depth for tree exploration"),
):
    """Explores repository file structure and returns hierarchical tree & ASCII representation."""
    try:
        intel = CodebaseIntelligence(repo_path)
        return intel.get_file_tree(max_depth=max_depth)
    except Exception as e:
        logger.error(f"Error exploring file tree in {repo_path}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/symbols")
def get_codebase_symbols(
    repo_path: str = Query(..., description="Local path to repository"),
    query: Optional[str] = Query(None, description="Symbol name or keyword to search"),
    kind: Optional[str] = Query(None, description="Filter by kind: class, function, method, interface, type, struct"),
    limit: int = Query(25, ge=1, le=100, description="Maximum symbols to return"),
):
    """Inspects AST symbols (classes, functions, methods, interfaces) across the codebase."""
    try:
        intel = CodebaseIntelligence(repo_path)
        if query:
            return intel.search_symbols(query=query, kind=kind, limit=limit)
        symbols = intel.index_repository_symbols()
        if kind:
            symbols = [s for s in symbols if s.kind.lower() == kind.lower()]
        return [s.to_dict() for s in symbols[:limit]]
    except Exception as e:
        logger.error(f"Error querying symbols in {repo_path}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/search")
def search_codebase(
    repo_path: str = Query(..., description="Local path to repository"),
    query: str = Query(..., description="Pattern or keyword to grep for"),
    is_regex: bool = Query(False, description="Treat query as regular expression"),
    case_sensitive: bool = Query(False, description="Case-sensitive search"),
    limit: int = Query(25, ge=1, le=100, description="Max results"),
):
    """Grep search across all code files in the repository."""
    try:
        intel = CodebaseIntelligence(repo_path)
        return intel.search_codebase(
            query=query,
            is_regex=is_regex,
            case_sensitive=case_sensitive,
            limit=limit,
        )
    except Exception as e:
        logger.error(f"Error searching codebase {repo_path}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/snippet")
def read_file_snippet(
    repo_path: str = Query(..., description="Local path to repository"),
    file_path: str = Query(..., description="Relative path to file"),
    start_line: int = Query(1, ge=1, description="Start line number"),
    end_line: Optional[int] = Query(None, ge=1, description="End line number"),
):
    """Reads a line range from a file with line numbers formatted for agent inspection."""
    try:
        intel = CodebaseIntelligence(repo_path)
        res = intel.read_file_snippet(
            rel_file_path=file_path,
            start_line=start_line,
            end_line=end_line,
        )
        if not res.get("success"):
            raise HTTPException(status_code=404, detail=res.get("error"))
        return res
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error reading snippet from {file_path}: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/context")
def get_task_relevant_context(
    repo_path: str = Query(..., description="Local path to repository"),
    task_description: str = Query(..., description="Task prompt / bug description"),
):
    """Computes task-relevant codebase index, symbols, and matched target files."""
    try:
        intel = CodebaseIntelligence(repo_path)
        return intel.get_task_relevant_context(task_description)
    except Exception as e:
        logger.error(f"Error computing task context in {repo_path}: {e}")
        raise HTTPException(status_code=500, detail=str(e))
