import os
import re
import json
import logging
import subprocess
import urllib.request
import urllib.parse
from pathlib import Path
from typing import Dict, Any, Optional, Tuple, List

from app.config import settings

logger = logging.getLogger("crewline.github_tools")


def get_github_token() -> Optional[str]:
    """Retrieve configured GitHub token."""
    return settings.GITHUB_TOKEN or None


def _make_github_request(
    endpoint: str,
    method: str = "GET",
    payload: Optional[Dict[str, Any]] = None,
    token: Optional[str] = None
) -> Tuple[int, Dict[str, Any]]:
    """Makes an authenticated JSON request to the GitHub REST API v3."""
    auth_token = token or get_github_token()
    if not auth_token:
        raise ValueError("GitHub token is not configured. Set GITHUB_TOKEN in your environment or backend/.env.")

    url = f"https://api.github.com{endpoint}" if endpoint.startswith("/") else endpoint
    headers = {
        "Authorization": f"token {auth_token}",
        "Accept": "application/vnd.github.v3+json",
        "User-Agent": "Crewline-Autonomous-SWE-Platform"
    }

    data_bytes = None
    if payload is not None:
        headers["Content-Type"] = "application/json"
        data_bytes = json.dumps(payload).encode("utf-8")

    req = urllib.request.Request(url, data=data_bytes, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            status_code = resp.getcode()
            body = resp.read().decode("utf-8")
            data = json.loads(body) if body else {}
            return status_code, data
    except urllib.error.HTTPError as e:
        err_body = e.read().decode("utf-8") if e.fp else ""
        try:
            err_data = json.loads(err_body)
        except Exception:
            err_data = {"message": err_body or str(e)}
        logger.error(f"GitHub API HTTPError {e.code}: {err_data}")
        return e.code, err_data
    except Exception as e:
        logger.error(f"GitHub API connection error: {e}")
        return 500, {"message": str(e)}


def get_authenticated_user() -> Dict[str, Any]:
    """Retrieves authenticated user profile from GitHub."""
    status, data = _make_github_request("/user", method="GET")
    if status == 200:
        return {
            "success": True,
            "login": data.get("login"),
            "name": data.get("name"),
            "avatar_url": data.get("avatar_url"),
            "html_url": data.get("html_url"),
            "public_repos": data.get("public_repos"),
        }
    return {
        "success": False,
        "error": data.get("message", "Authentication failed"),
        "status_code": status
    }


def parse_github_owner_repo(remote_url: str) -> Optional[Tuple[str, str]]:
    """
    Extracts (owner, repo) from GitHub URL.
    Supports:
      - https://github.com/owner/repo.git
      - https://github.com/owner/repo
      - git@github.com:owner/repo.git
    """
    clean = remote_url.strip()
    match = re.search(r"(?:^|https?://|git@)(?:www\.)?github\.com[/:]([a-zA-Z0-9_\-\.]+)/([a-zA-Z0-9_\-\.]+?)(?:\.git)?$", clean)
    if match:
        owner, repo = match.group(1), match.group(2)
        return owner, repo
    return None


def ensure_git_repo(repo_path: str) -> bool:
    """Ensures directory exists and is initialized as a git repository."""
    try:
        if not repo_path or not str(repo_path).strip():
            return False
        clean_path = os.path.abspath(str(repo_path).strip())
        os.makedirs(clean_path, exist_ok=True)
        git_dir = os.path.join(clean_path, ".git")
        if not os.path.isdir(git_dir):
            subprocess.run(["git", "init"], cwd=clean_path, capture_output=True, check=True)
            subprocess.run(["git", "branch", "-M", "main"], cwd=clean_path, capture_output=True)
        return True
    except Exception as e:
        logger.error(f"Failed to ensure git repo at {repo_path}: {e}")
        return False


def get_repo_remote_url(repo_path: str) -> Optional[str]:
    """Gets origin remote URL for local repository, if present."""
    if not repo_path or not os.path.exists(repo_path):
        return None
    try:
        res = subprocess.run(
            ["git", "remote", "get-url", "origin"],
            cwd=repo_path,
            capture_output=True,
            text=True
        )
        if res.returncode == 0:
            return res.stdout.strip()
        return None
    except Exception as e:
        logger.warning(f"Error checking remote URL in {repo_path}: {e}")
        return None


def get_repo_current_branch(repo_path: str) -> str:
    """Gets currently active git branch."""
    if not repo_path or not os.path.exists(repo_path):
        return "main"
    try:
        res = subprocess.run(
            ["git", "rev-parse", "--abbrev-ref", "HEAD"],
            cwd=repo_path,
            capture_output=True,
            text=True
        )
        if res.returncode == 0:
            return res.stdout.strip()
        return "main"
    except Exception:
        return "main"


def set_repo_remote_url(repo_path: str, remote_url: str) -> bool:
    """Sets or replaces the origin remote URL, ensuring directory and git repository exist."""
    try:
        if not repo_path or not str(repo_path).strip():
            return False
        clean_path = os.path.abspath(str(repo_path).strip())
        ensure_git_repo(clean_path)

        # Remove existing origin remote if present so git remote add succeeds cleanly
        subprocess.run(["git", "remote", "remove", "origin"], cwd=clean_path, capture_output=True)
        res = subprocess.run(
            ["git", "remote", "add", "origin", remote_url],
            cwd=clean_path,
            capture_output=True,
            text=True,
            check=True
        )
        return True
    except Exception as e:
        logger.error(f"Failed to set remote URL in {repo_path}: {e}")
        return False


def create_github_repo(
    name: str,
    private: bool = True,
    description: str = "Created autonomously via Crewline"
) -> Dict[str, Any]:
    """Creates a new repository under the authenticated user's account."""
    status, data = _make_github_request(
        "/user/repos",
        method="POST",
        payload={
            "name": name,
            "private": private,
            "description": description,
            "auto_init": False
        }
    )
    if status in (200, 201):
        return {
            "success": True,
            "name": data.get("name"),
            "full_name": data.get("full_name"),
            "html_url": data.get("html_url"),
            "clone_url": data.get("clone_url"),
            "default_branch": data.get("default_branch", "main")
        }
    return {
        "success": False,
        "error": data.get("message", "Failed to create repository on GitHub"),
        "status_code": status
    }


def prepare_and_commit_branch(
    repo_path: str,
    target_branch: str,
    commit_message: str
) -> Dict[str, Any]:
    """
    Checks out or creates target_branch, stages modified/untracked files, and commits.
    """
    try:
        # 1. Switch or create target branch
        curr = get_repo_current_branch(repo_path)
        if curr != target_branch:
            # Check if branch already exists
            branch_check = subprocess.run(
                ["git", "rev-parse", "--verify", target_branch],
                cwd=repo_path,
                capture_output=True,
                text=True
            )
            if branch_check.returncode == 0:
                subprocess.run(["git", "checkout", target_branch], cwd=repo_path, check=True)
            else:
                subprocess.run(["git", "checkout", "-b", target_branch], cwd=repo_path, check=True)

        # 2. Stage all changes
        subprocess.run(["git", "add", "."], cwd=repo_path, check=True)

        # 3. Check if anything is staged to commit
        diff_cached = subprocess.run(
            ["git", "diff", "--cached", "--quiet"],
            cwd=repo_path
        )
        if diff_cached.returncode != 0:
            # Changes exist, make commit
            subprocess.run(
                ["git", "commit", "-m", commit_message],
                cwd=repo_path,
                check=True
            )
            logger.info(f"Committed changes on branch {target_branch} in {repo_path}")

        commit_hash = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=repo_path,
            capture_output=True,
            text=True,
            check=True
        ).stdout.strip()

        return {
            "success": True,
            "branch": target_branch,
            "commit_hash": commit_hash
        }
    except Exception as e:
        logger.error(f"Error preparing and committing branch {target_branch}: {e}")
        return {
            "success": False,
            "error": str(e)
        }


def push_to_remote(
    repo_path: str,
    branch: str,
    force: bool = False
) -> Dict[str, Any]:
    """
    Pushes local branch to GitHub origin remote using authenticated PAT URL.
    """
    token = get_github_token()
    if not token:
        return {"success": False, "error": "No GitHub PAT configured."}

    remote_url = get_repo_remote_url(repo_path)
    if not remote_url:
        return {"success": False, "error": "No git remote 'origin' configured for this repository."}

    parsed = parse_github_owner_repo(remote_url)
    if not parsed:
        return {"success": False, "error": f"Remote URL '{remote_url}' is not a valid GitHub repository URL."}

    owner, repo_name = parsed
    # Format authenticated HTTPS push URL (safe, non-interactive)
    auth_push_url = f"https://{token}@github.com/{owner}/{repo_name}.git"

    push_args = ["git", "push", "-u", auth_push_url, f"{branch}:{branch}"]
    if force:
        push_args.append("--force")

    try:
        proc = subprocess.run(
            push_args,
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=30
        )
        if proc.returncode == 0:
            logger.info(f"Successfully pushed branch {branch} to {owner}/{repo_name}")
            return {
                "success": True,
                "remote_url": f"https://github.com/{owner}/{repo_name}",
                "branch": branch,
                "output": proc.stderr or proc.stdout
            }
        else:
            err_msg = proc.stderr.replace(token, "[REDACTED_PAT]")
            logger.error(f"Push failed: {err_msg}")
            return {
                "success": False,
                "error": err_msg
            }
    except Exception as e:
        logger.error(f"Exception during git push: {e}")
        return {
            "success": False,
            "error": str(e).replace(token, "[REDACTED_PAT]")
        }


def pull_from_remote(
    repo_path: str,
    branch: Optional[str] = None
) -> Dict[str, Any]:
    """
    Pulls latest commits from GitHub origin remote using authenticated PAT URL.
    """
    token = get_github_token()
    if not token:
        return {"success": False, "error": "No GitHub PAT configured."}

    remote_url = get_repo_remote_url(repo_path)
    if not remote_url:
        return {"success": False, "error": "No git remote 'origin' configured for this repository."}

    target_branch = branch or get_repo_current_branch(repo_path) or "main"

    parsed = parse_github_owner_repo(remote_url)
    if not parsed:
        return {"success": False, "error": f"Remote URL '{remote_url}' is not a valid GitHub repository URL."}

    owner, repo_name = parsed
    auth_pull_url = f"https://{token}@github.com/{owner}/{repo_name}.git"

    pull_args = ["git", "pull", auth_pull_url, target_branch]

    try:
        proc = subprocess.run(
            pull_args,
            cwd=repo_path,
            capture_output=True,
            text=True,
            timeout=30
        )
        if proc.returncode == 0:
            logger.info(f"Successfully pulled branch {target_branch} from {owner}/{repo_name}")
            return {
                "success": True,
                "remote_url": f"https://github.com/{owner}/{repo_name}",
                "branch": target_branch,
                "output": proc.stdout or proc.stderr
            }
        else:
            err_msg = proc.stderr.replace(token, "[REDACTED_PAT]")
            logger.error(f"Pull failed: {err_msg}")
            return {
                "success": False,
                "error": err_msg or proc.stdout.replace(token, "[REDACTED_PAT]")
            }
    except Exception as e:
        logger.error(f"Exception during git pull: {e}")
        return {
            "success": False,
            "error": str(e).replace(token, "[REDACTED_PAT]")
        }



def create_github_pull_request(
    remote_url: str,
    head_branch: str,
    base_branch: str = "main",
    title: str = "Autonomous SWE Update",
    body: str = ""
) -> Dict[str, Any]:
    """
    Creates a Pull Request on GitHub from head_branch into base_branch.
    """
    parsed = parse_github_owner_repo(remote_url)
    if not parsed:
        return {"success": False, "error": f"Invalid GitHub remote URL: {remote_url}"}

    owner, repo_name = parsed
    endpoint = f"/repos/{owner}/{repo_name}/pulls"

    status, data = _make_github_request(
        endpoint,
        method="POST",
        payload={
            "title": title,
            "head": head_branch,
            "base": base_branch,
            "body": body
        }
    )

    if status in (200, 201):
        return {
            "success": True,
            "pr_url": data.get("html_url"),
            "pr_number": data.get("number"),
            "title": data.get("title"),
            "head": head_branch,
            "base": base_branch
        }
    return {
        "success": False,
        "error": data.get("message", "Failed to create Pull Request"),
        "errors": data.get("errors", []),
        "status_code": status
    }
