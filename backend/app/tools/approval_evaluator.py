import re
from typing import Tuple, Optional, Dict, List, Set


DELETE_KEYWORDS: Set[str] = {
    "delete",
    "remove",
    "rm",
    "drop",
    "erase",
    "trash",
    "cleanup",
    "wipe",
    "destroy",
}

CREATE_NEW_KEYWORDS: Set[str] = {
    "create",
    "make a new",
    "new file",
    "add a new file",
    "add new file",
    "write a new file",
    "generate a new",
    "completely new file",
    "completly new file",
}


def is_delete_all_request(task_desc: str) -> bool:
    """Checks if user prompt requests wiping/deleting all files and folders."""
    t = task_desc.lower()
    return bool(
        re.search(r"\b(delete|remove|erase|clear|wipe|clean|destroy)\s+(all|everything|all\s+the)\b", t)
        or re.search(r"\bdelete\s+all\s+(files|folders|items|directories)\b", t)
        or re.search(r"\bwipe\s+(?:the\s+)?(?:repository|repo|folder|workspace)\b", t)
        or re.search(r"\b(?:empty\s+this\s+folder|folder\s+to\s+be\s+empty)\b", t)
    )


def is_delete_folder_request(task_desc: str) -> bool:
    """Checks if user prompt requests deleting a specific folder or directory."""
    if is_delete_all_request(task_desc):
        return False
    t = task_desc.lower()
    return bool(
        re.search(r"\b(delete|remove|rm|drop|erase)\s+(?:the\s+|a\s+|an\s+)?(?:folder|directory|dir)\b", t)
        or re.search(r"\b(delete|remove|rm|drop|erase)\s+(?:the\s+|a\s+|an\s+)?([a-zA-Z0-9_\-\./\\]+)\s+(?:folder|directory|dir)\b", t)
        or re.search(r"\b(?:folder|directory|dir)\s+(?:to\s+be\s+deleted|deleted)\b", t)
        or re.search(r"\bdelete\s+(?:folder|directory)\b", t)
    )


def extract_folder_name_from_task(task_desc: str) -> Optional[str]:
    """Extracts target folder name from prompt if specified."""
    t = task_desc.strip()
    # Match 'delete [the] folder [named/called] ["]foo["]'
    m1 = re.search(
        r"(?:delete|remove|rm|drop|erase)\s+(?:the\s+|a\s+|an\s+)?(?:folder|directory|dir)\s+(?:named\s+|called\s+)?[\"']?([a-zA-Z0-9_\-\./\\]+)[\"']?",
        t,
        re.IGNORECASE,
    )
    if m1 and m1.group(1).lower() not in {"and", "it", "the", "a", "an", "all", "everything", "file", "files"}:
        return m1.group(1).strip("\"'").rstrip("/\\")

    # Match 'delete [the] ["]foo["] folder'
    m2 = re.search(
        r"(?:delete|remove|rm|drop|erase)\s+(?:the\s+|a\s+|an\s+)?[\"']?([a-zA-Z0-9_\-\./\\]+)[\"']?\s+(?:folder|directory|dir)\b",
        t,
        re.IGNORECASE,
    )
    if m2 and m2.group(1).lower() not in {"and", "it", "the", "a", "an", "all", "everything", "file", "files"}:
        return m2.group(1).strip("\"'").rstrip("/\\")

    return None


def is_composite_wipe_and_create(task_desc: str) -> bool:
    """Checks if user prompt requests wiping/deleting existing workspace AND creating new files/features."""
    t = task_desc.lower()
    has_wipe = (
        is_delete_all_request(task_desc)
        or is_delete_folder_request(task_desc)
        or bool(re.search(r"\b(delete\s+all|wipe|clean\s+workspace|empty\s+this\s+folder)\b", t))
    )
    has_create = any(k in t for k in [
        "create", "build", "make", "setup", "generate", "write", "add", "scaffold",
        "html", "css", "calculator", "wonders", "react", "vue", "fastapi", "api",
        "app", "page", "website", "landing", "script", "code"
    ])
    return has_wipe and has_create


def evaluate_patch_risk(
    task_description: str,
    diff_patch: str,
    repo_files: Optional[Dict[str, str]] = None,
) -> Tuple[bool, Optional[str]]:
    """
    Evaluates whether a generated code patch carries high destructive risk
    that was NOT explicitly instructed by the user.

    Returns:
        (needs_approval: bool, reason: Optional[str])
    """
    task_lower = task_description.lower()
    if is_delete_all_request(task_description):
        if is_composite_wipe_and_create(task_description):
            return True, (
                "Are you sure you want to clean the workspace and create the requested files? "
                "Human approval is required before wiping old files and writing fresh project files."
            )
        return True, (
            "Are you sure you want to delete all files and folders in the repository? "
            "Human approval is required before permanently wiping all contents."
        )

    if is_delete_folder_request(task_description):
        folder_target = extract_folder_name_from_task(task_description) or "folder"
        return True, (
            f"Are you sure you want to delete the folder '{folder_target}' and all its contents? "
            f"Human approval is required before permanently deleting this directory."
        )

    if not diff_patch:
        return False, None

    repo_files = repo_files or {}
    has_explicit_delete = any(re.search(rf"\b{re.escape(kw)}\b", task_lower) for kw in DELETE_KEYWORDS)
    has_create_new = any(re.search(rf"\b{re.escape(kw)}\b", task_lower) for kw in CREATE_NEW_KEYWORDS)

    lines = diff_patch.splitlines()

    # 1. Detect Deleted Files
    # Look for 'deleted file mode' or '+++ /dev/null'
    deleted_files: List[str] = []
    for i, raw_line in enumerate(lines):
        line = raw_line.strip()
        if "deleted file mode" in line or line.startswith("+++ /dev/null"):
            # backtrack to find filename from --- a/ or diff --git a/
            for back in range(max(0, i - 4), i + 2):
                if back < len(lines):
                    b_line = lines[back].strip()
                    if b_line.startswith("--- a/"):
                        del_name = b_line.split("--- a/", 1)[1].strip()
                        if del_name not in deleted_files:
                            deleted_files.append(del_name)
                        break
                    elif b_line.startswith("diff --git a/"):
                        remainder = b_line.split("diff --git a/", 1)[1].strip()
                        if " b/" in remainder:
                            del_name = remainder.split(" b/", 1)[0].strip()
                        else:
                            del_name = remainder.split(" ", 1)[0].strip()
                        if del_name not in deleted_files:
                            deleted_files.append(del_name)
                        break

    if deleted_files or has_explicit_delete:
        if len(deleted_files) > 3:
            del_label = f"{len(deleted_files)} files ({', '.join(deleted_files[:3])}, ...)"
        elif deleted_files:
            del_label = ", ".join(deleted_files)
        else:
            del_label = "file"
            del_match = re.search(r"(?:delete|remove|rm|drop|erase)\s+(?:file\s+)?([a-zA-Z0-9_\-\./]+)", task_description, re.IGNORECASE)
            if del_match:
                del_label = del_match.group(1)
        return True, (
            f"Are you sure you want to delete '{del_label}'? Human approval is required before permanently deleting this file."
        )

    # 2. Detect Overwrite of Existing Files on 'Create New' requests
    # When user asks to 'create a new file named X', but X already exists in the repo
    created_or_modified_files: List[str] = []
    old_files_in_diff: List[str] = []
    for raw_line in lines:
        line = raw_line.strip()
        if line.startswith("+++ b/") or line.startswith("+++ "):
            target = line.split(" ", 1)[1].lstrip("b/").strip()
            if target != "/dev/null" and target not in created_or_modified_files:
                created_or_modified_files.append(target)
        elif line.startswith("--- a/") and not line.startswith("--- /dev/null"):
            old_source = line.split("--- a/", 1)[1].strip()
            if old_source not in old_files_in_diff:
                old_files_in_diff.append(old_source)

    if has_create_new:
        # Check diff headers directly (file existed in git before)
        for old_fname in old_files_in_diff:
            if old_fname in created_or_modified_files:
                return True, (
                    f"Overwriting existing file '{old_fname}' with a new file. "
                    f"The file already exists in the repository."
                )

        # Check repo_files dictionary
        for fname in created_or_modified_files:
            existing_match = None
            fname_lower = fname.lower()
            for existing_path in repo_files.keys():
                if existing_path.lower() == fname_lower or existing_path.lower().endswith("/" + fname_lower):
                    existing_match = existing_path
                    break

            if existing_match:
                existing_content = repo_files.get(existing_match, "")
                if existing_content.strip():
                    return True, (
                        f"Overwriting existing file '{fname}' with a new file. "
                        f"The file already exists with {len(existing_content.splitlines())} lines of code."
                    )

    # 3. Detect Massive Code Deletions without delete prompt
    # E.g. > 50 lines deleted and < 5 lines added
    deleted_lines_count = sum(1 for line in lines if line.startswith("-") and not line.startswith("---"))
    added_lines_count = sum(1 for line in lines if line.startswith("+") and not line.startswith("+++"))

    if deleted_lines_count >= 50 and added_lines_count < 5 and not has_explicit_delete:
        return True, (
            f"Large destructive change: {deleted_lines_count} lines deleted and only "
            f"{added_lines_count} added, without an explicit delete instruction."
        )

    return False, None
