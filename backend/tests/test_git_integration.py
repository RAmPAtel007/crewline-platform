import os
import shutil
import tempfile
import subprocess
from pathlib import Path
from fastapi.testclient import TestClient

from app.main import app
from app.tools.github_tools import parse_github_owner_repo

client = TestClient(app)


def test_parse_github_owner_repo():
    """Verify regex parsing for various GitHub remote formats."""
    assert parse_github_owner_repo("https://github.com/example-owner/example-repo.git") == ("example-owner", "example-repo")
    assert parse_github_owner_repo("https://github.com/example-owner/example-repo") == ("example-owner", "example-repo")
    assert parse_github_owner_repo("git@github.com:example-owner/example-repo.git") == ("example-owner", "example-repo")
    assert parse_github_owner_repo("https://gitlab.com/example-owner/example-repo.git") is None


def test_git_status_endpoint_on_temp_repo():
    """Verify /api/git/status on a freshly initialized git repo."""
    with tempfile.TemporaryDirectory() as tmpdir:
        # Initialize bare git repo
        subprocess.run(["git", "init"], cwd=tmpdir, check=True, capture_output=True)
        
        resp = client.get("/api/git/status", params={"repo_path": tmpdir})
        assert resp.status_code == 200
        data = resp.json()
        assert data["remote_configured"] is False
        assert data["remote_url"] is None
        assert "current_branch" in data


def test_git_setup_remote_validation():
    """Verify validation when linking existing remote or missing parameters."""
    with tempfile.TemporaryDirectory() as tmpdir:
        subprocess.run(["git", "init"], cwd=tmpdir, check=True, capture_output=True)

        # Missing repo_name for create_new
        resp = client.post("/api/git/setup-remote", json={
            "repo_path": tmpdir,
            "action": "create_new"
        })
        assert resp.status_code == 400

        # Invalid URL for link_existing
        resp2 = client.post("/api/git/setup-remote", json={
            "repo_path": tmpdir,
            "action": "link_existing",
            "remote_url": "https://not-github.com/foo/bar"
        })
        assert resp2.status_code == 400

        # Valid GitHub link
        resp3 = client.post("/api/git/setup-remote", json={
            "repo_path": tmpdir,
            "action": "link_existing",
            "remote_url": "https://github.com/example-owner/test-repo.git"
        })
        assert resp3.status_code == 200
        assert resp3.json()["success"] is True


def test_git_pull_validation_no_remote():
    """Verify /api/git/pull requires remote origin."""
    with tempfile.TemporaryDirectory() as tmpdir:
        subprocess.run(["git", "init"], cwd=tmpdir, check=True, capture_output=True)
        resp = client.post("/api/git/pull", json={
            "repo_path": tmpdir,
            "branch": "main"
        })
        assert resp.status_code == 400
        assert "No remote repository configured" in resp.json()["detail"]

