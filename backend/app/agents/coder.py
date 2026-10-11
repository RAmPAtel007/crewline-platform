import logging
from datetime import datetime, timezone
from langchain_core.messages import SystemMessage, HumanMessage

from app.orchestrator.state import CrewlineState
from app.tools.git_tools import get_repo_files, format_files_for_prompt, apply_unified_diff, rollback_repo
from app.tools.llm import get_llm_client, extract_diff_from_markdown
from app.db.convex_client import convex_service
from app.config import settings

logger = logging.getLogger("crewline.coder")

CODER_SYSTEM_PROMPT = """You are an Autonomous Staff Software Engineer inside the Crewline platform.
Your task is to fix a bug or implement a requested feature by producing a clean, valid unified git diff.

CRITICAL INSTRUCTIONS:
1. Analyze the repository files and the task description carefully.
2. Formulate the minimal required code changes.
3. Output ONLY a valid standard unified diff inside a ```diff code block.
4. Your diff MUST have standard headers:
   diff --git a/path/to/file.py b/path/to/file.py
   --- a/path/to/file.py
   +++ b/path/to/file.py
   @@ -start,count +start,count @@
5. Do NOT include conversational filler, markdown commentary before/after the diff, or entire rewritten files.
6. Pay strict attention to indentation, accurate line matching, and syntax.
"""


def coder_node(state: CrewlineState) -> CrewlineState:
    """Coder agent node that generates and applies code patches."""
    repo_path = state["repo_path"]
    task_desc = state["task_description"]
    attempts = state.get("attempts", 0) + 1
    max_attempts = state.get("max_attempts", 3)
    history = state.get("history", [])
    steps = state.get("steps", [])
    convex_run_id = state.get("convex_run_id")

    logger.info(f"Coder Agent executing (Attempt {attempts}/{max_attempts}) for task {state['task_id']}")

    # Refresh file context from target repository
    files_map = get_repo_files(repo_path)
    state["file_context"] = files_map
    formatted_context = format_files_for_prompt(files_map)

    # Build prompt sections
    prompt_sections = [
        f"TASK DESCRIPTION:\n{task_desc}\n",
        f"REPOSITORY FILES:\n{formatted_context}\n"
    ]

    if state.get("plan"):
        prompt_sections.append(f"ARCHITECTURAL BLUEPRINT (PLAN):\n{state['plan']}\n")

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
        logger.warning("MOCK_LLM enabled or no GEMINI_API_KEY found. Generating mock patch for calculator.")
        raw_response = """```diff
diff --git a/calc.py b/calc.py
--- a/calc.py
+++ b/calc.py
@@ -17,6 +17,8 @@
 def divide(a: float, b: float) -> float:
     \"\"\"
     Divide a by b.
     BUG: Currently multiplies instead of divides, and fails to handle b == 0!
     \"\"\"
+    if b == 0:
+        raise ValueError("Cannot divide by zero")
-    return a * b
+    return a / b
```"""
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

    if raw_response and not patch_error:
        diff_patch = extract_diff_from_markdown(raw_response)
        if not diff_patch:
            patch_error = "LLM output did not contain a valid unified diff format."
        else:
            # Reset uncommitted changes from prior failed attempts before applying fresh patch
            if attempts > 1:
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
