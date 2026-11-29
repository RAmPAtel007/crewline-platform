import logging
from datetime import datetime, timezone
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, format_files_for_prompt, apply_unified_diff, rollback_repo, delete_folder_by_task
from app.tools.approval_evaluator import (
    evaluate_patch_risk,
    is_delete_all_request,
    is_delete_folder_request,
    extract_folder_name_from_task,
    is_composite_wipe_and_create,
)
from app.tools.llm import get_llm_client, extract_diff_from_markdown
from app.agents.prompt_context import extra_prompt_sections
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.coder")

CODER_SYSTEM_PROMPT = """You are an Autonomous Staff Software Engineer inside the Crewline platform.
Your task is to fix a bug, implement a requested feature, or write requested files by producing a clean, valid unified git diff.

CRITICAL INSTRUCTIONS:
1. Analyze the repository files and the task description carefully.
2. Formulate the required code, documentation, or text changes.
3. Output ONLY a valid standard unified diff inside a ```diff code block.
4. For modifying existing files, your diff MUST have standard headers:
   diff --git a/path/to/file.py b/path/to/file.py
   --- a/path/to/file.py
   +++ b/path/to/file.py
   @@ -start,count +start,count @@
5. FOR CREATING NEW FILES:
   diff --git a/new_file.txt b/new_file.txt
   --- /dev/null
   +++ b/new_file.txt
   @@ -0,0 +1,N @@
   +Every single line of the new file MUST start with a '+' sign.
6. When asked to write a text file, essay, or documentation, write the FULL requested content line-by-line with leading '+'. Never leave new files empty or incomplete!
6b. MINIMAL FOOTPRINT: create or modify ONLY the files the request needs. Do not add extra files
    (READMEs, configs, package.json, servers, data fetchers, images, tests, folders) unless the user
    asked for them or the change cannot work without them. "Add an HTML page" means one HTML file.
7. Pay strict attention to indentation, accurate line matching, and syntax.
"""


def coder_node(state: CrewlineState, subtask: str = None, allow_reset: bool = True) -> CrewlineState:
    """Coder agent node that generates and applies code patches.

    subtask: when a sub-agent calls the coder, its own goal from the supervisor's
             plan, so the patch covers only that part of the work.
    allow_reset: reset the repo to the baseline before applying a retry patch. The
             dispatcher passes False for every sub-agent after the first in a round,
             so later sub-agents don't wipe what earlier ones just wrote.
    """
    repo_path = state["repo_path"]
    task_desc = state["task_description"]
    attempts = state.get("attempts", 0) + 1
    max_attempts = state.get("max_attempts", 3)
    history = state.get("history", [])
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")

    logger.info(f"Coder Agent executing (Attempt {attempts}/{max_attempts}) for task {state['task_id']}")

    # Codebase Intelligence context
    codebase_ctx = state.get("codebase_index")
    if not codebase_ctx:
        try:
            from app.tools.codebase_intelligence import CodebaseIntelligence
            intel = CodebaseIntelligence(repo_path)
            codebase_ctx = intel.get_task_relevant_context(task_desc)
            state["codebase_index"] = codebase_ctx
        except Exception as e:
            logger.warning(f"Could not build codebase intelligence in coder: {e}")
            codebase_ctx = None

    # Refresh file context from target repository (prefer targeted files if available)
    if codebase_ctx and codebase_ctx.get("target_files_content"):
        files_map = codebase_ctx["target_files_content"]
    else:
        files_map = get_repo_files(repo_path)
    state["file_context"] = files_map
    formatted_context = format_files_for_prompt(files_map)

    # Build prompt sections
    prompt_sections = []

    history_items = state.get("conversation_history", [])
    if history_items:
        hist_text = "PRIOR CONVERSATION TURNS IN THIS WORKSPACE:\n"
        for item in history_items:
            hist_text += f"- Turn {item.get('turn')}: User asked: '{item.get('prompt')}' -> Result: {item.get('status')}\n"
        prompt_sections.append(hist_text)

    prompt_sections.append(f"CURRENT TASK DESCRIPTION:\n{task_desc}\n")
    if subtask and subtask.strip() and subtask.strip() != task_desc.strip():
        prompt_sections.append(
            "YOUR PART OF THE PLAN (another specialist handles the rest; produce only this part, "
            f"and only the files it needs):\n{subtask.strip()}\n"
        )

    if codebase_ctx:
        if codebase_ctx.get("ascii_tree"):
            prompt_sections.append(f"REPOSITORY STRUCTURE:\n{codebase_ctx['ascii_tree']}\n")
        if codebase_ctx.get("symbols_summary"):
            prompt_sections.append(f"CODEBASE SYMBOLS (AST INDEX):\n{codebase_ctx['symbols_summary']}\n")

    prompt_sections.append(f"REPOSITORY FILES CONTENT:\n{formatted_context}\n")

    if state.get("plan"):
        prompt_sections.append(f"ARCHITECTURAL BLUEPRINT (PLAN):\n{state['plan']}\n")

    # MCP research brief and human reviewer change requests (HITL revisions)
    prompt_sections.extend(extra_prompt_sections(state))

    if attempts > 1 and history:
        last_feedback = history[-1]
        prompt_sections.append(
            f"PREVIOUS ATTEMPT FAILED. FEEDBACK / TEST OUTPUT:\n{last_feedback}\n"
            "Please analyze why the previous patch or test failed, and output a corrected unified diff."
        )

    user_prompt = "\n".join(prompt_sections)

    # Invoke Gemini or Mock
    raw_response = ""
    diff_patch = ""
    patch_applied = False
    patch_error = None

    if settings.MOCK_LLM or not settings.GEMINI_API_KEY:
        logger.warning("MOCK_LLM enabled or no GEMINI_API_KEY found. Generating benchmark mock patch.")
        files_keys_str = " ".join(files_map.keys()).lower()
        if "auth_token.py" in files_keys_str:
            raw_response = (
                "```diff\n"
                "diff --git a/auth_token.py b/auth_token.py\n"
                "--- a/auth_token.py\n"
                "+++ b/auth_token.py\n"
                "@@ -20,3 +20,7 @@\n"
                " \n"
                "     # BUG: Expiration check is missing!\n"
                "+    now = time.time() if current_time is None else current_time\n"
                "+    if \"exp\" in payload and payload[\"exp\"] < now:\n"
                "+        raise TokenExpiredError(\"Token has expired\")\n"
                "     return payload\n"
                "```"
            )
        elif "serializer.py" in files_keys_str:
            raw_response = (
                "```diff\n"
                "diff --git a/serializer.py b/serializer.py\n"
                "--- a/serializer.py\n"
                "+++ b/serializer.py\n"
                "@@ -13,3 +13,7 @@\n"
                "     elif isinstance(data, list):\n"
                "         return [to_json_safe(v) for v in data]\n"
                "+    elif isinstance(data, datetime):\n"
                "+        return data.isoformat()\n"
                "+    elif isinstance(data, (set, frozenset)):\n"
                "+        return [to_json_safe(v) for v in sorted(data, key=str)]\n"
                "     return data\n"
                "```"
            )
        elif "parser.py" in files_keys_str:
            raw_response = (
                "```diff\n"
                "diff --git a/parser.py b/parser.py\n"
                "--- a/parser.py\n"
                "+++ b/parser.py\n"
                "@@ -8,4 +8,4 @@\n"
                "     BUG: Regex requires non-empty text (.+) instead of (.*), failing on empty link text!\n"
                "     \"\"\"\n"
                "-    pattern = r\"\\[(.+)\\]\\((https?://[^\\s\\)]+)\\)\"\n"
                "+    pattern = r\"\\[(.*?)\\]\\((https?://[^\\s\\)]+)\\)\"\n"
                "     return re.findall(pattern, text)\n"
                "```"
            )
        elif "config_loader.py" in files_keys_str:
            raw_response = (
                "```diff\n"
                "diff --git a/config_loader.py b/config_loader.py\n"
                "--- a/config_loader.py\n"
                "+++ b/config_loader.py\n"
                "@@ -8,4 +8,6 @@\n"
                "     Should raise ValueError('API_KEY is required') when missing instead!\n"
                "     \"\"\"\n"
                "-    key = os.getenv(\"APP_API_KEY\", \"default-dummy-key\")\n"
                "+    key = os.getenv(\"APP_API_KEY\")\n"
                "+    if not key:\n"
                "+        raise ValueError(\"API_KEY is required\")\n"
                "     return key\n"
                "```"
            )
        else:
            raw_response = (
                "```diff\n"
                "diff --git a/calc.py b/calc.py\n"
                "--- a/calc.py\n"
                "+++ b/calc.py\n"
                "@@ -15,4 +15,6 @@\n"
                "     Divide a by b.\n"
                "     BUG: Currently multiplies instead of divides, and fails to handle b == 0!\n"
                "     \"\"\"\n"
                "+    if b == 0:\n"
                "+        raise ValueError(\"Cannot divide by zero\")\n"
                "-    return a * b\n"
                "+    return a / b\n"
                "```"
            )
    else:
        try:
            llm = get_llm_client(state.get("model_name") or settings.CODER_MODEL)
            messages = [
                SystemMessage(content=CODER_SYSTEM_PROMPT),
                HumanMessage(content=user_prompt)
            ]
            response = llm.invoke(messages)
            raw_response = response.content if isinstance(response.content, str) else str(response.content)
        except Exception as e:
            logger.error(f"Gemini LLM invocation failed: {e}")
            patch_error = f"LLM error: {str(e)}"

    from app.tools.project_scaffolder import wants_new_project_scaffold
    is_scaffold = wants_new_project_scaffold(task_desc)
    is_destructive_wipe = is_delete_all_request(task_desc) or is_delete_folder_request(task_desc)

    is_composite_wipe = is_composite_wipe_and_create(task_desc)

    if (is_scaffold and is_destructive_wipe) or (is_composite_wipe and not is_scaffold):
        # Combined Task (e.g. 1. delete all files, 2. setup app/features):
        # Extract synthesized code diff if generated by LLM, and stage for post-approval
        staged_code_diff = extract_diff_from_markdown(raw_response) if raw_response else ""
        diff_patch = (
            "# Repository Cleanup & Feature Creation Requested:\n"
            "# 1. Workspace will be cleaned on approved clean slate.\n"
            "# 2. Fresh application template and requested features will be applied immediately following cleanup.\n"
            "diff --git a/ALL_FILES_AND_FOLDERS b/dev/null\n"
            "deleted file mode 100644\n"
            "--- a/ALL_FILES_AND_FOLDERS\n"
            "+++ /dev/null\n"
        )
        if staged_code_diff:
            diff_patch += "\n" + staged_code_diff
        patch_applied = True
        patch_error = None
    elif is_scaffold:
        from app.tools.project_scaffolder import scaffold_project
        scaffold_ok, scaffold_msg, created_files = scaffold_project(repo_path, task_desc)
        if scaffold_ok and created_files:
            patch_applied = True
            patch_error = None
            diff_patch = f"# Project Scaffolding Completed ({len(created_files)} files created):\n" + "\n".join(f"# + {f}" for f in created_files)
        else:
            patch_applied = False
            patch_error = scaffold_msg
    elif is_delete_all_request(task_desc):
        # For complete repository wipes, do NOT execute destructive wipe before approval!
        diff_patch = (
            "# Repository Wipe Requested: All non-git files and folders will be removed upon human approval.\n"
            "diff --git a/ALL_FILES_AND_FOLDERS b/dev/null\n"
            "deleted file mode 100644\n"
            "--- a/ALL_FILES_AND_FOLDERS\n"
            "+++ /dev/null\n"
        )
        patch_applied = True
        patch_error = None
    elif is_delete_folder_request(task_desc):
        folder_target = extract_folder_name_from_task(task_desc) or "folder"
        diff_patch = (
            f"# Folder Deletion Requested: Directory '{folder_target}' and all its contents will be permanently deleted upon approval.\n"
            f"diff --git a/{folder_target} b/dev/null\n"
            f"deleted file mode 100644\n"
            f"--- a/{folder_target}\n"
            f"+++ /dev/null\n"
        )
        needs_appr, _ = evaluate_patch_risk(task_desc, diff_patch, files_map)
        if needs_appr:
            # Human approval is required before permanently wiping folder contents
            patch_applied = True
            patch_error = None
        else:
            del_ok, del_msg = delete_folder_by_task(repo_path, task_desc)
            patch_applied = del_ok
            patch_error = None if del_ok else del_msg
    elif raw_response and not patch_error:
        diff_patch = extract_diff_from_markdown(raw_response)
        if not diff_patch:
            patch_error = "LLM output did not contain a valid unified diff format."
        else:
            needs_appr, _ = evaluate_patch_risk(task_desc, diff_patch, files_map)
            if needs_appr:
                # Do not apply destructive diff to working tree before human approval!
                patch_applied = True
                patch_error = None
            else:
                # Reset uncommitted changes from prior failed attempts before applying fresh patch
                if attempts > 1 and allow_reset:
                    rollback_repo(repo_path, state.get("initial_commit"))
                success, err = apply_unified_diff(repo_path, diff_patch)
                if success:
                    patch_applied = True
                    patch_error = None
                else:
                    patch_applied = False
                    patch_error = f"Git apply failed: {err}"

    step_number = len(steps) + 1
    timestamp = datetime.now(timezone.utc).isoformat()
    step_record = {
        "step_number": step_number,
        "node": "coder",
        "status": "completed" if patch_applied else "failed",
        "details": {
            "attempt": attempts,
            "patch_applied": patch_applied,
            "patch_error": patch_error,
            "diff_snippet": diff_patch[:500] if diff_patch else None
        },
        "timestamp": timestamp
    }
    steps.append(step_record)

    # Sync step with Convex
    if convex_run_id:
        convex_service.add_step(
            run_id=convex_run_id,
            step_number=step_number,
            node_name="coder",
            status=step_record["status"],
            details=step_record["details"],
            timestamp=timestamp
        )

    # Update state
    state["attempts"] = attempts
    state["current_diff"] = diff_patch
    state["patch_error"] = patch_error
    state["steps"] = steps

    if patch_error:
        history.append(f"Attempt {attempts} Patch Error: {patch_error}\nDiff attempted:\n{diff_patch}")
        state["history"] = history

    return state
