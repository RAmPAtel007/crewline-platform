import os
import subprocess
from pathlib import Path
from typing import Dict, Tuple, Optional


IGNORED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    "node_modules",
    ".next",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".pio",
}

ALLOWED_EXTENSIONS = {
    ".py",
    ".js",
    ".ts",
    ".jsx",
    ".tsx",
    ".c",
    ".cpp",
    ".h",
    ".hpp",
    ".json",
    ".md",
    ".txt",
    ".ini",
    ".cfg",
    ".toml",
    ".yaml",
    ".yml",
    ".ino",
}


def ensure_git_repo(repo_path: str) -> str:
    """Ensure directory is an initialized git repository with at least one baseline commit."""
    path = Path(repo_path).resolve()
    if not path.exists():
        raise FileNotFoundError(f"Target repository path does not exist: {path}")

    git_dir = path / ".git"
    if not git_dir.exists():
        subprocess.run(["git", "init"], cwd=str(path), check=True, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.email", "agent@crewline.dev"], cwd=str(path), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Crewline Agent"], cwd=str(path), check=True, capture_output=True)
        subprocess.run(["git", "add", "."], cwd=str(path), check=True, capture_output=True)
        subprocess.run(["git", "commit", "-m", "Baseline commit for Crewline tracking"], cwd=str(path), check=True, capture_output=True)

    # Fetch HEAD commit SHA
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), capture_output=True, text=True)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()

    # If no commit exists yet, create one
    subprocess.run(["git", "add", "."], cwd=str(path), check=True, capture_output=True)
    subprocess.run(["git", "commit", "-m", "Baseline commit for Crewline tracking"], cwd=str(path), check=True, capture_output=True)
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), capture_output=True, text=True)
    return res.stdout.strip()


def get_repo_files(repo_path: str, max_file_size_kb: int = 100) -> Dict[str, str]:
    """Scans repository and returns dictionary of relative_path -> file_content."""
    path = Path(repo_path).resolve()
    files_map: Dict[str, str] = {}

    for root, dirs, files in os.walk(path):
        # Filter ignored directories in-place
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

        for file in files:
            file_path = Path(root) / file
            if file_path.suffix.lower() in ALLOWED_EXTENSIONS or file in {"Makefile", "Dockerfile", "CMakeLists.txt", "platformio.ini"}:
                try:
                    if file_path.stat().st_size <= max_file_size_kb * 1024:
                        rel_path = file_path.relative_to(path).as_posix()
                        content = file_path.read_text(encoding="utf-8", errors="replace")
                        files_map[rel_path] = content
                except Exception:
                    pass

    return files_map


def format_files_for_prompt(files_map: Dict[str, str]) -> str:
    """Formats file dictionary with line numbers and file boundaries for LLM context."""
    formatted_chunks = []
    for rel_path, content in files_map.items():
        lines = content.splitlines()
        numbered_lines = [f"{i+1:4d} | {line}" for i, line in enumerate(lines)]
        formatted_chunks.append(f"=== FILE: {rel_path} ===\n" + "\n".join(numbered_lines))
    return "\n\n".join(formatted_chunks)


def apply_unified_diff(repo_path: str, patch_str: str) -> Tuple[bool, str]:
    """
    Applies a standard unified git diff to the target repository.
    Returns (success: bool, error_message: str).
    """
    path = Path(repo_path).resolve()
    patch_str = patch_str.strip()
    if not patch_str:
        return False, "Empty diff patch received."

    # Normalize newlines
    patch_str = patch_str.replace("\r\n", "\n") + "\n"

    # 1. Attempt standard git apply with whitespace fix
    proc = subprocess.run(
        ["git", "apply", "--whitespace=fix", "-"],
        input=patch_str,
        cwd=str(path),
        capture_output=True,
        text=True,
    )

    if proc.returncode == 0:
        return True, ""

    # 2. Fallback: git apply ignoring whitespace discrepancies
    fallback_proc = subprocess.run(
        ["git", "apply", "--ignore-space-change", "--ignore-whitespace", "-"],
        input=patch_str,
        cwd=str(path),
        capture_output=True,
        text=True,
    )

    if fallback_proc.returncode == 0:
        return True, ""

    error_msg = proc.stderr.strip() or fallback_proc.stderr.strip() or "git apply failed with non-zero exit code"
    return False, error_msg


def rollback_repo(repo_path: str, commit_sha: Optional[str] = None) -> Tuple[bool, str]:
    """Rolls back the target repository to a clean state or specific commit SHA."""
    path = Path(repo_path).resolve()
    try:
        if commit_sha:
            subprocess.run(["git", "reset", "--hard", commit_sha], cwd=str(path), capture_output=True, text=True, check=True)
        else:
            subprocess.run(["git", "reset", "--hard", "HEAD"], cwd=str(path), capture_output=True, text=True, check=True)
        subprocess.run(["git", "clean", "-fd"], cwd=str(path), capture_output=True, text=True, check=True)
        return True, "Rollback successful."
    except subprocess.CalledProcessError as e:
        return False, f"Rollback failed: {e.stderr}"


def get_git_diff(repo_path: str) -> str:
    """Returns current unstaged and staged diff relative to baseline."""
    path = Path(repo_path).resolve()
    try:
        proc = subprocess.run(["git", "diff", "HEAD"], cwd=str(path), capture_output=True, text=True)
        return proc.stdout.strip()
    except Exception as e:
        return f"Error retrieving git diff: {str(e)}"
