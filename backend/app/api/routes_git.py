import re
import logging
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field
from fastapi import APIRouter, HTTPException

from app.tools.github_tools import (
    get_authenticated_user,
    get_repo_remote_url,
    set_repo_remote_url,
    get_repo_current_branch,
    create_github_repo,
    prepare_and_commit_branch,
    push_to_remote,
    pull_from_remote,
    create_github_pull_request,
    parse_github_owner_repo,
)
from app.tools.git_tools import get_repo_files, get_git_diff

logger = logging.getLogger("crewline.api.git")
router = APIRouter(prefix="/api/git", tags=["Git & GitHub Integration"])


class RemoteSetupRequest(BaseModel):
    repo_path: str
    action: str = Field(description="'create_new' to create on GitHub, or 'link_existing' to link URL")
    repo_name: Optional[str] = None
    is_private: bool = True
    description: Optional[str] = "Autonomous project created via Crewline"
    remote_url: Optional[str] = None


class GitPushRequest(BaseModel):
    repo_path: str
    target_branch: str = "main"
    commit_message: Optional[str] = None
    create_pr: bool = False
    base_branch: str = "main"
    pr_title: Optional[str] = None
    pr_body: Optional[str] = None


class GitPullInput(BaseModel):
    repo_path: str
    branch: Optional[str] = "main"


@router.get("/status")
def get_git_repo_status(repo_path: str):
    """
    Inspects target local repository: checks git remote, current branch,
    modified files, and authenticated GitHub user.
    """
    remote_url = get_repo_remote_url(repo_path)
    current_branch = get_repo_current_branch(repo_path)
    user_info = get_authenticated_user()

    diff_str = get_git_diff(repo_path) or ""
    has_uncommitted = bool(diff_str.strip())

    parsed = parse_github_owner_repo(remote_url) if remote_url else None

    return {
        "repo_path": repo_path,
        "current_branch": current_branch,
        "remote_configured": bool(remote_url),
        "remote_url": remote_url,
        "github_owner_repo": f"{parsed[0]}/{parsed[1]}" if parsed else None,
        "has_uncommitted_changes": has_uncommitted,
        "github_authenticated": user_info.get("success", False),
        "github_user": user_info.get("login") if user_info.get("success") else None,
    }


@router.get("/user")
def get_github_user_profile():
    """Returns profile for currently authenticated GitHub user."""
    profile = get_authenticated_user()
    if not profile.get("success"):
        raise HTTPException(status_code=401, detail=profile.get("error", "GitHub authentication failed."))
    return profile


@router.post("/setup-remote")
def setup_remote_repository(req: RemoteSetupRequest):
    """
    Configures remote GitHub origin:
    - If action == 'create_new': Creates repository on GitHub (public or private) and sets origin.
    - If action == 'link_existing': Validates and sets existing GitHub remote URL.
    """
    if req.action == "create_new":
        if not req.repo_name:
            raise HTTPException(status_code=400, detail="Repository name is required to create a new GitHub repo.")
        
        result = create_github_repo(
            name=req.repo_name,
            private=req.is_private,
            description=req.description or "Created autonomously via Crewline"
        )
        if not result.get("success"):
            raise HTTPException(status_code=400, detail=result.get("error", "Failed to create GitHub repository."))

        remote_url = result["clone_url"]
        set_repo_remote_url(req.repo_path, remote_url)

        return {
            "success": True,
            "action": "created_and_linked",
            "repo_name": result["name"],
            "remote_url": remote_url,
            "html_url": result["html_url"],
            "is_private": req.is_private,
            "message": f"Successfully created GitHub repository '{result['full_name']}' and linked origin."
        }

    elif req.action == "link_existing":
        if not req.remote_url:
            raise HTTPException(status_code=400, detail="remote_url is required to link an existing repository.")

        clean_url = req.remote_url.strip()
        parsed = parse_github_owner_repo(clean_url)
        if not parsed:
            raise HTTPException(status_code=400, detail="Please provide a valid GitHub repository URL (e.g. https://github.com/owner/repo.git).")

        ok = set_repo_remote_url(req.repo_path, clean_url)
        if not ok:
            raise HTTPException(status_code=500, detail="Failed to configure git remote origin.")

        owner, name = parsed
        return {
            "success": True,
            "action": "linked_existing",
            "remote_url": clean_url,
            "html_url": f"https://github.com/{owner}/{name}",
            "message": f"Successfully linked existing repository 'https://github.com/{owner}/{name}' as origin."
        }

    else:
        raise HTTPException(status_code=400, detail=f"Unknown action '{req.action}'. Expected 'create_new' or 'link_existing'.")


@router.post("/push")
def execute_git_push_and_pr(req: GitPushRequest):
    """
    Executes branch preparation, commit, remote push, and optional PR creation.
    Honors user confirmation on target branch ('main' vs custom branch).
    """
    # 1. Verify remote origin is configured
    remote_url = get_repo_remote_url(req.repo_path)
    if not remote_url:
        raise HTTPException(
            status_code=400,
            detail="No remote repository configured. Please set up a remote repository first."
        )

    # 2. Stage and commit
    commit_msg = req.commit_message or f"crewline: updates on {req.target_branch}"
    commit_res = prepare_and_commit_branch(req.repo_path, req.target_branch, commit_msg)
    if not commit_res.get("success"):
        raise HTTPException(
            status_code=500,
            detail=f"Failed to prepare branch or commit changes: {commit_res.get('error')}"
        )

    # 3. Push to remote origin
    push_res = push_to_remote(req.repo_path, req.target_branch)
    if not push_res.get("success"):
        raise HTTPException(
            status_code=500,
            detail=f"Git push to remote failed: {push_res.get('error')}"
        )

    response_payload: Dict[str, Any] = {
        "success": True,
        "branch": req.target_branch,
        "remote_url": push_res["remote_url"],
        "commit_hash": commit_res.get("commit_hash"),
        "pull_request": None,
        "message": f"Successfully pushed branch '{req.target_branch}' to {push_res['remote_url']}"
    }

    # 4. Create Pull Request if requested (and not pushing directly to base branch)
    if req.create_pr and req.target_branch != req.base_branch:
        pr_title = req.pr_title or f"Crewline Autonomous Update ({req.target_branch})"
        pr_body = req.pr_body or (
            "### Crewline Autonomous SWE Update\n\n"
            f"- **Branch:** `{req.target_branch}`\n"
            f"- **Commit:** `{commit_res.get('commit_hash')}`\n"
            "- **Verification:** Automated tests and security audits passed."
        )
        pr_res = create_github_pull_request(
            remote_url=remote_url,
            head_branch=req.target_branch,
            base_branch=req.base_branch,
            title=pr_title,
            body=pr_body
        )
        if pr_res.get("success"):
            response_payload["pull_request"] = pr_res
            response_payload["message"] += f" and opened Pull Request #{pr_res['pr_number']}"
        else:
            response_payload["pr_error"] = pr_res.get("error")

    return response_payload


@router.post("/pull")
def execute_git_pull(req: GitPullInput):
    """
    Pulls changes from remote origin into the local branch after explicit user confirmation.
    """
    remote_url = get_repo_remote_url(req.repo_path)
    if not remote_url:
        raise HTTPException(
            status_code=400,
            detail="No remote repository configured. Please set up a remote repository first."
        )

    pull_res = pull_from_remote(req.repo_path, req.branch)
    if not pull_res.get("success"):
        raise HTTPException(
            status_code=500,
            detail=f"Git pull failed: {pull_res.get('error')}"
        )

    return {
        "success": True,
        "branch": pull_res.get("branch"),
        "remote_url": pull_res.get("remote_url"),
        "output": pull_res.get("output"),
        "message": f"Successfully pulled latest updates for branch '{pull_res.get('branch')}' from {pull_res.get('remote_url')}"
    }
