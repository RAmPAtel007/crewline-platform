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
