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
    if not diff_patch:
        return False, None

    repo_files = repo_files or {}
    task_lower = task_description.lower()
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
                        del_name = b_line.split("diff --git a/", 1)[1].split(" ", 1)[0].strip()
                        if del_name not in deleted_files:
                            deleted_files.append(del_name)
                        break

    if deleted_files or has_explicit_delete:
        del_label = ", ".join(deleted_files) if deleted_files else "file"
        if not deleted_files:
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
