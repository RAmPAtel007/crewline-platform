import os
import stat
import shutil
import subprocess
from pathlib import Path
from typing import Dict, Tuple, Optional


def resolve_repo_path(repo_path: str) -> Path:
    """
    Robustly resolves repo_path against:
    1. Absolute path or current working directory
    2. Project workspace root (Crewline/)
    3. Parent of current working directory
    """
    if not repo_path:
        return Path.cwd().resolve()

    p = Path(repo_path)
    if p.is_absolute() and p.exists():
        return p.resolve()

    # Direct CWD check
    cwd_candidate = (Path.cwd() / p).resolve()
    if cwd_candidate.exists():
        return cwd_candidate

    # Project root check via file hierarchy: git_tools.py is in backend/app/tools/
    # parents[3] is project root Crewline/
    try:
        proj_root = Path(__file__).resolve().parents[3]
        root_candidate = (proj_root / p).resolve()
        if root_candidate.exists():
            return root_candidate
    except Exception:
        pass

    # Parent directory check (e.g. if CWD is backend/)
    parent_candidate = (Path.cwd().parent / p).resolve()
    if parent_candidate.exists():
        return parent_candidate

    # Fallback to CWD resolution
    return cwd_candidate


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
    ".html",
    ".css",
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
    ".sh",
    ".bat",
    ".ps1",
    ".sql",
    ".env",
}


def strip_bom_from_repo(repo_path: Path):
    """Strips UTF-8 BOM from text files to prevent git diff & patch failures on Windows."""
    for root, dirs, files in os.walk(repo_path):
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]
        for file in files:
            file_path = Path(root) / file
            if file_path.suffix.lower() in ALLOWED_EXTENSIONS or file in {"Makefile", "Dockerfile"}:
                try:
                    data = file_path.read_bytes()
                    if data.startswith(b"\xef\xbb\xbf"):
                        file_path.write_bytes(data[3:])
                except Exception:
                    pass


def ensure_git_repo(repo_path: str) -> str:
    """Ensure directory is an initialized git repository with at least one baseline commit."""
    path = resolve_repo_path(repo_path)
    if not path.exists():
        raise FileNotFoundError(f"Target repository path does not exist: {path}")

    # Strip any Windows UTF-8 BOM markers before committing
    strip_bom_from_repo(path)

    git_dir = path / ".git"
    if not git_dir.exists():
        subprocess.run(["git", "init"], cwd=str(path), check=True, capture_output=True, text=True)
        subprocess.run(["git", "config", "user.email", "agent@crewline.dev"], cwd=str(path), check=True, capture_output=True)
        subprocess.run(["git", "config", "user.name", "Crewline Agent"], cwd=str(path), check=True, capture_output=True)

    # Stage any existing files or untracked files before baseline
    subprocess.run(["git", "add", "-A"], cwd=str(path), check=True, capture_output=True)
    status_res = subprocess.run(["git", "status", "--porcelain"], cwd=str(path), capture_output=True, text=True)
    if status_res.stdout.strip():
        subprocess.run(["git", "commit", "-m", "Baseline snapshot for Crewline tracking"], cwd=str(path), check=True, capture_output=True)

    # Fetch HEAD commit SHA
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), capture_output=True, text=True)
    if res.returncode == 0 and res.stdout.strip():
        return res.stdout.strip()

    # If no commit exists yet, create one
    subprocess.run(["git", "commit", "--allow-empty", "-m", "Baseline commit for Crewline tracking"], cwd=str(path), check=True, capture_output=True)
    res = subprocess.run(["git", "rev-parse", "HEAD"], cwd=str(path), capture_output=True, text=True)
    return res.stdout.strip()


def get_repo_files(repo_path: str, max_file_size_kb: int = 100) -> Dict[str, str]:
    """Scans repository and returns dictionary of relative_path -> file_content."""
    path = resolve_repo_path(repo_path)
    files_map: Dict[str, str] = {}

    for root, dirs, files in os.walk(path):
        # Filter ignored directories in-place
        dirs[:] = [d for d in dirs if d not in IGNORED_DIRS and not d.startswith(".")]

        for file in files:
            file_path = Path(root) / file
            is_allowed = (
                file_path.suffix.lower() in ALLOWED_EXTENSIONS
                or file in {"Makefile", "Dockerfile", "CMakeLists.txt", "platformio.ini", "Procfile", "LICENSE"}
                or (not file_path.suffix and not file.startswith("."))
            )
            if is_allowed:
                try:
                    if file_path.stat().st_size <= max_file_size_kb * 1024:
                        rel_path = file_path.relative_to(path).as_posix()
                        content = file_path.read_text(encoding="utf-8-sig", errors="replace")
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


def _find_file_case_insensitive(repo_path: Path, rel_str: str) -> Optional[Path]:
    """Locate file path case-insensitively on Windows, handling potential repo name prefix."""
    clean_parts = Path(rel_str).parts
    if clean_parts and clean_parts[0].lower() == repo_path.name.lower():
        clean_rel = str(Path(*clean_parts[1:])) if len(clean_parts) > 1 else ""
    else:
        clean_rel = rel_str

    if not clean_rel:
        return None

    direct = (repo_path / clean_rel).resolve()
    if direct.exists():
        return direct
    parent_dir = (repo_path / Path(clean_rel).parent).resolve()
    if parent_dir.exists() and parent_dir.is_dir():
        target_lower = Path(clean_rel).name.lower()
        for f in parent_dir.iterdir():
            if f.name.lower() == target_lower:
                return f
    return None


def apply_diff_python_fallback(repo_path: Path, patch_str: str) -> Tuple[bool, str]:
    """
    Fallback parser and applier when git apply fails due to Windows BOM,
    newline discrepancies, file deletion, or file creation.
    """
    try:
        lines = patch_str.splitlines()
        applied_any = False
        i = 0
        while i < len(lines):
            line = lines[i]

            # Case A: File Deletion (+++ /dev/null or deleted file mode)
            if "deleted file mode" in line or line.startswith("+++ /dev/null"):
                # Find deleted file target from previous --- a/ or diff --git line
                del_path = None
                for back in range(max(0, i - 4), i + 2):
                    if back < len(lines):
                        if lines[back].startswith("--- a/"):
                            del_path = lines[back].split("--- a/", 1)[1].strip()
                            break
                        elif lines[back].startswith("diff --git a/"):
                            remainder = lines[back].split("diff --git a/", 1)[1].strip()
                            if " b/" in remainder:
                                del_path = remainder.split(" b/", 1)[0].strip()
                            else:
                                del_path = remainder.split(" ", 1)[0].strip()
                            break
                if del_path:
                    # Strip leading repo name if LLM included it
                    clean_parts = Path(del_path).parts
                    if clean_parts and clean_parts[0].lower() == repo_path.name.lower():
                        del_path = str(Path(*clean_parts[1:])) if len(clean_parts) > 1 else ""

                if del_path:
                    target_file = _find_file_case_insensitive(repo_path, del_path)
                    if not target_file:
                        cand = (repo_path / del_path).resolve()
                        if cand.exists():
                            target_file = cand

                    if target_file and target_file.exists():
                        if target_file.is_file() or target_file.is_symlink():
                            target_file.unlink()
                        elif target_file.is_dir():
                            shutil.rmtree(target_file, ignore_errors=True)
                        applied_any = True

                        # Clean up empty parent directory if left behind
                        try:
                            parent = target_file.parent
                            if parent != repo_path and parent.is_dir() and not any(parent.iterdir()):
                                parent.rmdir()
                        except Exception:
                            pass
                i += 1
                continue

            # Case B: File Creation (--- /dev/null)
            if line.startswith("--- /dev/null"):
                i += 1
                if i < len(lines) and (lines[i].startswith("+++ b/") or lines[i].startswith("+++ ")):
                    target_rel = lines[i].split(" ", 1)[1].lstrip("b/").strip()
                    target_file = (repo_path / target_rel).resolve()
                    i += 1
                    while i < len(lines) and not lines[i].startswith("@@") and not lines[i].startswith("diff --git"):
                        i += 1
                    if i < len(lines) and lines[i].startswith("@@"):
                        i += 1
                    new_lines = []
                    while i < len(lines) and not lines[i].startswith("diff --git") and not lines[i].startswith("--- "):
                        cl = lines[i]
                        if cl.startswith("@@"):
                            i += 1
                            continue
                        if cl.startswith("+"):
                            new_lines.append(cl[1:])
                        elif not cl.startswith("-"):
                            # LLM omitted leading '+', but lines belong to this new file
                            new_lines.append(cl)
                        i += 1
                    target_file.parent.mkdir(parents=True, exist_ok=True)
                    target_file.write_text("\n".join(new_lines) + "\n", encoding="utf-8")
                    applied_any = True
                    continue

            # Case C: Standard Modification
            if line.startswith("+++ b/") or line.startswith("+++ "):
                target_rel = line.split(" ", 1)[1].lstrip("b/").strip()
                target_file = _find_file_case_insensitive(repo_path, target_rel)
                if not target_file or not target_file.exists():
                    i += 1
                    continue

                # Advance to hunk header
                i += 1
                while i < len(lines) and not lines[i].startswith("@@"):
                    i += 1

                if i >= len(lines):
                    break

                # Collect hunk diff lines
                old_hunk_lines = []
                new_hunk_lines = []
                i += 1
                while i < len(lines) and not lines[i].startswith("@@") and not lines[i].startswith("diff --git") and not lines[i].startswith("--- "):
                    hl = lines[i]
                    if hl.startswith("-"):
                        old_hunk_lines.append(hl[1:])
                    elif hl.startswith("+"):
                        new_hunk_lines.append(hl[1:])
                    elif hl.startswith(" "):
                        old_hunk_lines.append(hl[1:])
                        new_hunk_lines.append(hl[1:])
                    i += 1

                old_chunk = "\n".join(old_hunk_lines)
                new_chunk = "\n".join(new_hunk_lines)

                # Read target file with BOM tolerance
                file_text = target_file.read_text(encoding="utf-8-sig", errors="replace")
                had_crlf = "\r\n" in file_text
                norm_text = file_text.replace("\r\n", "\n")

                if old_chunk in norm_text:
                    norm_text = norm_text.replace(old_chunk, new_chunk, 1)
                    if had_crlf:
                        norm_text = norm_text.replace("\n", "\r\n")

                    target_file.write_text(norm_text, encoding="utf-8")
                    applied_any = True
                continue
            i += 1

        if applied_any:
            subprocess.run(["git", "add", "-A"], cwd=str(repo_path), capture_output=True, text=True)
            return True, ""
        return False, "Python fallback patcher could not find matching target lines."
    except Exception as e:
        return False, f"Python fallback patcher error: {str(e)}"


def apply_unified_diff(repo_path: str, patch_str: str) -> Tuple[bool, str]:
    """
    Applies a standard unified git diff to the target repository.
    Returns (success: bool, error_message: str).
    """
    path = resolve_repo_path(repo_path)
    patch_str = patch_str.strip()
    if not patch_str:
        return False, "Empty diff patch received."

    # Strip markdown code fences if present (e.g. ```diff or ```)
    if "```diff" in patch_str:
        patch_str = patch_str.replace("```diff", "")
    if "```" in patch_str:
        patch_str = patch_str.replace("```", "")
    patch_str = patch_str.strip()
    if not patch_str:
        return False, "Empty diff patch received after stripping markdown."

    # Strip BOM from target files in repo before applying patch
    strip_bom_from_repo(path)

    # Normalize newlines
    patch_str = patch_str.replace("\r\n", "\n") + "\n"

    # Strip leading repository directory name from diff paths if present (e.g. a/New folder/file.txt -> a/file.txt)
    repo_name = path.name
    if repo_name:
        patch_str = patch_str.replace(f"a/{repo_name}/", "a/")
        patch_str = patch_str.replace(f"b/{repo_name}/", "b/")

    # Ensure standard diff --git header if missing
    import re
    if not patch_str.startswith("diff --git"):
        header_match = re.search(r"--- a/(.*?)\n\+\+\+ b/(.*?)\n", patch_str)
        if header_match:
            path_a, path_b = header_match.group(1), header_match.group(2)
            patch_str = f"diff --git a/{path_a} b/{path_b}\n" + patch_str

    # Normalize new file hunks if LLM omitted leading '+'
    if "--- /dev/null" in patch_str:
        norm_lines = []
        in_new_file = False
        in_hunk = False
        for pline in patch_str.splitlines():
            if pline.startswith("--- /dev/null"):
                in_new_file = True
                norm_lines.append(pline)
            elif in_new_file and (pline.startswith("+++ b/") or pline.startswith("+++ ")):
                norm_lines.append(pline)
            elif in_new_file and pline.startswith("@@"):
                in_hunk = True
                norm_lines.append(pline)
            elif in_new_file and in_hunk:
                if pline.startswith("diff --git") or pline.startswith("--- "):
                    in_new_file = False
                    in_hunk = False
                    norm_lines.append(pline)
                elif not pline.startswith("+") and not pline.startswith("-"):
                    norm_lines.append("+" + pline)
                else:
                    norm_lines.append(pline)
            else:
                norm_lines.append(pline)
        patch_str = "\n".join(norm_lines) + "\n"

    # 1. Standard git apply with whitespace fix
    proc = subprocess.run(
        ["git", "apply", "--whitespace=fix", "-"],
        input=patch_str,
        cwd=str(path),
        capture_output=True,
        text=True,
    )
    if proc.returncode == 0:
        return True, ""

    # 2. Fallback: ignore whitespace discrepancies
    proc2 = subprocess.run(
        ["git", "apply", "--ignore-space-change", "--ignore-whitespace", "-"],
        input=patch_str,
        cwd=str(path),
        capture_output=True,
        text=True,
    )
    if proc2.returncode == 0:
        return True, ""

    # 3. Fallback: recount lines
    proc3 = subprocess.run(
        ["git", "apply", "--recount", "--ignore-whitespace", "-"],
        input=patch_str,
        cwd=str(path),
        capture_output=True,
        text=True,
    )
    if proc3.returncode == 0:
        return True, ""

    # 4. Fallback: Python direct hunk patcher
    fb_success, fb_err = apply_diff_python_fallback(path, patch_str)
    if fb_success:
        return True, ""

    error_msg = proc.stderr.strip() or proc2.stderr.strip() or fb_err or "git apply failed"
    return False, error_msg


def rollback_repo(repo_path: str, commit_sha: Optional[str] = None) -> Tuple[bool, str]:
    """Rolls back the target repository to a clean state or specific commit SHA."""
    path = resolve_repo_path(repo_path)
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
    path = resolve_repo_path(repo_path)
    try:
        proc = subprocess.run(["git", "diff", "HEAD"], cwd=str(path), capture_output=True, text=True)
        return proc.stdout.strip()
    except Exception as e:
        return f"Error retrieving git diff: {str(e)}"


def wipe_repo_contents(repo_path: str) -> Tuple[bool, str]:
    """
    Completely removes all files and subdirectories from repo_path except the .git directory.
    Stages the deletion with git add -A.
    """
    path = resolve_repo_path(repo_path)
    if not path.exists() or not path.is_dir():
        return False, f"Directory does not exist: {repo_path}"

    deleted_count = 0
    try:
        for item in path.iterdir():
            if item.name == ".git":
                continue
            if item.is_file() or item.is_symlink():
                try:
                    os.chmod(item, stat.S_IWRITE)
                except Exception:
                    pass
                item.unlink()
                deleted_count += 1
            elif item.is_dir():
                def _on_rm_error(func, fpath, exc_info):
                    try:
                        os.chmod(fpath, stat.S_IWRITE)
                        func(fpath)
                    except Exception:
                        pass
                shutil.rmtree(item, onerror=_on_rm_error)
                deleted_count += 1

        subprocess.run(["git", "add", "-A"], cwd=str(path), capture_output=True, text=True, check=True)
        return True, f"Successfully wiped {deleted_count} items from repository."
    except Exception as e:
        return False, f"Failed to wipe repository: {str(e)}"


def delete_folder_by_task(repo_path: str, task_desc: str) -> Tuple[bool, str]:
    """
    Locates and permanently deletes the targeted folder/directory from repo_path
    matching user prompt instructions, and stages the deletion with git add -A.
    """
    from app.tools.approval_evaluator import extract_folder_name_from_task

    path = resolve_repo_path(repo_path)
    if not path.exists() or not path.is_dir():
        return False, f"Target directory does not exist: {repo_path}"

    def _remove_readonly(func, fpath, exc_info):
        try:
            os.chmod(fpath, stat.S_IWRITE)
            func(fpath)
        except Exception:
            pass

    cand_name = extract_folder_name_from_task(task_desc)
    target_dirs: List[Path] = []

    if cand_name:
        # 1. Look for direct match
        cand_path = (path / cand_name).resolve()
        if cand_path.exists() and cand_path.is_dir() and cand_path != path:
            target_dirs.append(cand_path)
        else:
            # 2. Case-insensitive search across repo
            cand_lower = Path(cand_name).name.lower()
            for root, dirs, _ in os.walk(path):
                dirs[:] = [d for d in dirs if d != ".git" and d != "__pycache__"]
                for d in dirs:
                    if d.lower() == cand_lower or (Path(root) / d).resolve() == cand_path:
                        target_dirs.append(Path(root) / d)
    else:
        # Prompt said 'delete a folder' / 'delete the folder' without a specific name
        # Find all user subdirectories excluding protected ones
        for item in path.iterdir():
            if item.is_dir() and item.name not in {".git", "__pycache__", ".venv", "venv", "node_modules"}:
                target_dirs.append(item)

    if not target_dirs:
        # If still not found, check if cand_name had a file extension or partial path
        return False, f"Could not find matching directory '{cand_name or 'folder'}' in {repo_path}"

    deleted_names = []
    for t_dir in target_dirs:
        try:
            # Security safety check: never delete the root repo or .git
            if t_dir == path or t_dir.name == ".git" or path not in t_dir.parents:
                continue

            rel = t_dir.relative_to(path).as_posix()
            shutil.rmtree(t_dir, onerror=_remove_readonly)
            deleted_names.append(rel)
        except Exception as err:
            logger.warning(f"Error removing directory {t_dir}: {err}")

    if deleted_names:
        try:
            subprocess.run(["git", "add", "-A"], cwd=str(path), capture_output=True, text=True)
        except Exception:
            pass
        return True, f"Successfully deleted folder(s): {', '.join(deleted_names)}"

    return False, f"Failed to delete directory: {cand_name or 'folder'}"

