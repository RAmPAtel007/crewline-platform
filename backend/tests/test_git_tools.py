import tempfile
from pathlib import Path
from app.tools.git_tools import ensure_git_repo, get_repo_files, apply_unified_diff, rollback_repo, get_git_diff


def test_ensure_git_repo_and_file_extraction():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        test_file = tmp_path / "hello.py"
        test_file.write_text("print('hello world')\n", encoding="utf-8")

        commit_sha = ensure_git_repo(tmpdir)
        assert len(commit_sha) == 40

        files_map = get_repo_files(tmpdir)
        assert "hello.py" in files_map
        assert "print('hello world')" in files_map["hello.py"]


def test_apply_diff_and_rollback():
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir)
        test_file = tmp_path / "main.py"
        test_file.write_text("def run():\n    return False\n", encoding="utf-8")

        commit_sha = ensure_git_repo(tmpdir)

        diff = """diff --git a/main.py b/main.py
--- a/main.py
+++ b/main.py
@@ -1,2 +1,2 @@
 def run():
-    return False
+    return True
"""
        success, err = apply_unified_diff(tmpdir, diff)
        assert success is True
        assert test_file.read_text(encoding="utf-8") == "def run():\n    return True\n"

        # Test Rollback
        rollback_success, msg = rollback_repo(tmpdir, commit_sha)
        assert rollback_success is True
        assert test_file.read_text(encoding="utf-8") == "def run():\n    return False\n"


def test_apply_diff_new_file_without_plus_prefix():
    """Verify that new files without leading '+' (common LLM essay output) are preserved."""
    with tempfile.TemporaryDirectory() as tmpdir:
        ensure_git_repo(tmpdir)
        new_file_patch = """diff --git a/essay.txt b/essay.txt
--- /dev/null
+++ b/essay.txt
@@ -0,0 +1,3 @@
The cow is a gentle domestic animal.
It provides nourishing milk and helps in agriculture.
Cows are respected in many cultures.
"""
        success, err = apply_unified_diff(tmpdir, new_file_patch)
        assert success is True, f"Failed: {err}"
        written = (Path(tmpdir) / "essay.txt").read_text(encoding="utf-8")
        assert "The cow is a gentle domestic animal." in written
        assert "Cows are respected in many cultures." in written
