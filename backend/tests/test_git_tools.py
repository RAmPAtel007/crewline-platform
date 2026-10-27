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


def test_apply_diff_deletion_with_space_in_path():
    """Verify deleting a file when repo directory or file path has spaces."""
    import tempfile
    from app.tools.git_tools import wipe_repo_contents
    with tempfile.TemporaryDirectory() as tmpdir:
        folder_with_space = Path(tmpdir) / "New folder"
        folder_with_space.mkdir()
        ensure_git_repo(str(folder_with_space))

        target = folder_with_space / "hehe.txt"
        target.write_text("sample content", encoding="utf-8")
        assert target.exists()

        del_patch = """diff --git a/New folder/hehe.txt b/New folder/hehe.txt
deleted file mode 100644
--- a/New folder/hehe.txt
+++ /dev/null
"""
        success, err = apply_unified_diff(str(folder_with_space), del_patch)
        assert success is True, f"Failed: {err}"
        assert not target.exists(), "Target file should have been deleted"


def test_wipe_repo_contents():
    """Verify wipe_repo_contents removes all files and subdirectories while preserving .git."""
    import tempfile
    from app.tools.git_tools import wipe_repo_contents
    with tempfile.TemporaryDirectory() as tmpdir:
        ensure_git_repo(tmpdir)
        p = Path(tmpdir)
        (p / "file1.txt").write_text("hello", encoding="utf-8")
        (p / "no_ext").write_text("text without extension", encoding="utf-8")
        sub = p / "images"
        sub.mkdir()
        (sub / "photo.jpg").write_bytes(b"dummy image bytes")

        assert (p / "file1.txt").exists()
        assert (p / "no_ext").exists()
        assert sub.exists()

        success, msg = wipe_repo_contents(tmpdir)
        assert success is True, f"Wipe failed: {msg}"
        assert not (p / "file1.txt").exists()
        assert not (p / "no_ext").exists()
        assert not sub.exists()
        assert (p / ".git").exists(), ".git directory must always be preserved!"


def test_get_repo_files_extensionless_and_html():
    """Verify get_repo_files includes HTML, CSS, and extensionless text files."""
    import tempfile
    with tempfile.TemporaryDirectory() as tmpdir:
        p = Path(tmpdir)
        (p / "index.html").write_text("<h1>Hi</h1>", encoding="utf-8")
        (p / "style.css").write_text("body { color: red; }", encoding="utf-8")
        (p / "kk").write_text("An essay about something", encoding="utf-8")
        (p / "sambullys").write_text("Another text file", encoding="utf-8")

        files_map = get_repo_files(tmpdir)
        assert "index.html" in files_map
        assert "style.css" in files_map
        assert "kk" in files_map
        assert "sambullys" in files_map

