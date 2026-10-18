import pytest
from app.tools.security_scanner import scan_diff_security
from app.agents.reviewer import reviewer_node
from app.agents.approval import approval_node
from app.orchestrator.state import CrewlineState


def test_clean_patch_passes_security():
    """A clean diff without secrets or dangerous functions should pass with score 100."""
    clean_diff = """diff --git a/calc.py b/calc.py
--- a/calc.py
+++ b/calc.py
@@ -1,2 +1,4 @@
 def divide(a, b):
+    if b == 0:
+        raise ValueError("Cannot divide by zero")
     return a / b
"""
    result = scan_diff_security(clean_diff)
    assert result["passed"] is True
    assert result["risk_level"] == "SAFE"
    assert result["score"] == 100
    assert len(result["issues"]) == 0


def test_detects_leaked_openai_and_aws_keys():
    """Diff containing hardcoded API keys must be flagged as CRITICAL."""
    leaked_diff = """diff --git a/config.py b/config.py
--- a/config.py
+++ b/config.py
@@ -1,2 +1,3 @@
+OPENAI_KEY = "sk-1234567890abcdef1234567890abcdef"
+AWS_ACCESS_KEY_ID = "AKIA1234567890ABCDEF"
"""
    result = scan_diff_security(leaked_diff)
    assert result["passed"] is False
    assert result["risk_level"] == "CRITICAL"
    rules = [i["rule"] for i in result["issues"]]
    assert "OpenAI API Key" in rules
    assert "AWS Access Key" in rules


def test_detects_arbitrary_code_execution_eval():
    """Diff introducing eval() or exec() must be flagged as CRITICAL."""
    vuln_diff = """diff --git a/handler.py b/handler.py
--- a/handler.py
+++ b/handler.py
@@ -1,2 +1,3 @@
 def run_user_code(user_input):
+    return eval(user_input)
"""
    result = scan_diff_security(vuln_diff)
    assert result["passed"] is False
    assert result["risk_level"] == "CRITICAL"
    assert any("eval" in i["rule"] for i in result["issues"])


def test_detects_command_injection():
    """Diff introducing os.system or shell=True must be flagged as HIGH."""
    vuln_diff = """diff --git a/utils.py b/utils.py
--- a/utils.py
+++ b/utils.py
@@ -1,2 +1,3 @@
 import os
+os.system("rm -rf " + target_dir)
"""
    result = scan_diff_security(vuln_diff)
    assert result["passed"] is False
    assert result["risk_level"] in ("HIGH", "CRITICAL")
    assert any("os.system" in i["rule"] for i in result["issues"])


def test_detects_python_syntax_error():
    """Diff introducing invalid python syntax is caught via AST."""
    bad_syntax_diff = """diff --git a/broken.py b/broken.py
--- a/broken.py
+++ b/broken.py
@@ -1,2 +1,2 @@
+def broken_func(
"""
    result = scan_diff_security(bad_syntax_diff)
    assert result["passed"] is False
    assert any("SyntaxError" in i["message"] for i in result["issues"])


def test_reviewer_node_execution():
    """Reviewer agent node populates state review_report and steps."""
    state: CrewlineState = {
        "task_id": "test-task",
        "convex_run_id": None,
        "repo_path": "toy_repos/math_calculator",
        "task_description": "fix calc",
        "target_type": "software",
        "model_name": "gemini",
        "initial_commit": "HEAD",
        "file_context": {},
        "attempts": 1,
        "max_attempts": 3,
        "status": "RUNNING",
        "current_diff": """diff --git a/calc.py b/calc.py
--- a/calc.py
+++ b/calc.py
@@ -1,2 +1,2 @@
+def divide(a, b): return a / b
""",
        "patch_error": None,
        "test_passed": False,
        "test_output": "",
        "history": [],
        "steps": [],
        "plan": None,
        "approval_required": False,
        "approval_reason": None,
        "review_report": None,
        "error_message": None,
    }

    updated_state = reviewer_node(state)
    assert updated_state["review_report"] is not None
    assert updated_state["review_report"]["passed"] is True
    assert len(updated_state["steps"]) == 1
    assert updated_state["steps"][0]["node"] == "reviewer"


def test_approval_node_escalates_on_security_risk():
    """Approval node must halt and request human approval when security issues are flagged."""
    state: CrewlineState = {
        "task_id": "test-task",
        "convex_run_id": None,
        "repo_path": "toy_repos/math_calculator",
        "task_description": "update settings",
        "target_type": "software",
        "model_name": "gemini",
        "initial_commit": "HEAD",
        "file_context": {},
        "attempts": 1,
        "max_attempts": 3,
        "status": "RUNNING",
        "current_diff": "",
        "patch_error": None,
        "test_passed": False,
        "test_output": "",
        "history": [],
        "steps": [],
        "plan": None,
        "approval_required": False,
        "approval_reason": None,
        "review_report": {
            "passed": False,
            "risk_level": "CRITICAL",
            "score": 30,
            "issues": [{
                "rule": "OpenAI API Key",
                "message": "Potential OpenAI API Key detected in patch addition"
            }],
        },
        "error_message": None,
    }

    updated_state = approval_node(state)
    assert updated_state["status"] == "WAITING_APPROVAL"
    assert updated_state["approval_required"] is True
    assert "Security Alert" in updated_state["approval_reason"]
