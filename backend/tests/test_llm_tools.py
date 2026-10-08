from app.tools.llm import extract_diff_from_markdown
from app.schemas.task import TaskRequest, TaskResponse, StepRecord


def test_extract_diff_from_fenced_markdown():
    sample = """
Here is the fix for the issue:
```diff
diff --git a/calc.py b/calc.py
--- a/calc.py
+++ b/calc.py
@@ -1,2 +1,2 @@
-def divide(a, b): return a * b
+def divide(a, b): return a / b
```
Let me know if you need anything else!
"""
    diff = extract_diff_from_markdown(sample)
    assert diff.startswith("diff --git a/calc.py b/calc.py")
    assert "+def divide(a, b): return a / b" in diff


def test_extract_diff_from_patch_fence():
    sample = """
```patch
diff --git a/main.cpp b/main.cpp
--- a/main.cpp
+++ b/main.cpp
@@ -5,1 +5,1 @@
-Serial.begin(9600);
+Serial.begin(115200);
```
"""
    diff = extract_diff_from_markdown(sample)
    assert "Serial.begin(115200);" in diff


def test_task_schemas():
    req = TaskRequest(
        repo_path_or_url="/tmp/repo",
        task_description="Fix bug in calculation",
        target_type="software",
        max_attempts=3,
    )
    assert req.target_type == "software"
    assert req.max_attempts == 3

    res = TaskResponse(
        task_id="task-123",
        status="PENDING",
        repo_path="/tmp/repo",
        task_description="Fix bug in calculation",
        attempts=0,
        max_attempts=3,
    )
    assert res.task_id == "task-123"
    assert res.status == "PENDING"
