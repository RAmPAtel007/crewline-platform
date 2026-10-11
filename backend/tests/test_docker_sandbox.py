import sys
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock

from app.tools.docker_sandbox import is_docker_available, run_sandboxed_tests
from app.config import settings


def test_docker_availability_returns_bool():
    """Verify is_docker_available returns a boolean without throwing exceptions."""
    available = is_docker_available(timeout_sec=1.0)
    assert isinstance(available, bool)


def test_sandboxed_tests_local_fallback():
    """Verify that when Docker is disabled or unavailable, local runner executes successfully."""
    source_toy = Path(__file__).resolve().parent.parent.parent / "toy_repos" / "math_calculator"

    with tempfile.TemporaryDirectory() as tmpdir:
        dest_toy = Path(tmpdir) / "math_calculator"
        shutil.copytree(source_toy, dest_toy)

        # Force USE_DOCKER_SANDBOX to False to test fallback path
        with patch.object(settings, "USE_DOCKER_SANDBOX", False):
            passed, output, mode = run_sandboxed_tests(str(dest_toy))
            assert mode == "local_subprocess"
            assert isinstance(output, str)
            assert len(output) > 0


def test_sandboxed_tests_docker_mocked_success():
    """Verify behavior when Docker execution is mocked and passes."""
    mock_proc = MagicMock()
    mock_proc.returncode = 0
    mock_proc.stdout = "================== 5 passed in 0.05s =================="
    mock_proc.stderr = ""

    with patch("app.tools.docker_sandbox.is_docker_available", return_value=True):
        with patch.object(settings, "USE_DOCKER_SANDBOX", True):
            with patch("subprocess.run", return_value=mock_proc):
                passed, output, mode = run_sandboxed_tests("/dummy/repo")
                assert passed is True
                assert mode == "docker_sandbox"
                assert "[DOCKER SANDBOX ISOLATION ACTIVE]" in output


def test_sandboxed_tests_docker_mocked_failure():
    """Verify behavior when Docker container executes and tests fail."""
    mock_proc = MagicMock()
    mock_proc.returncode = 1
    mock_proc.stdout = "FAILED test_calc.py::test_divide"
    mock_proc.stderr = ""

    with patch("app.tools.docker_sandbox.is_docker_available", return_value=True):
        with patch.object(settings, "USE_DOCKER_SANDBOX", True):
            with patch("subprocess.run", return_value=mock_proc):
                passed, output, mode = run_sandboxed_tests("/dummy/repo")
                assert passed is False
                assert mode == "docker_sandbox"
                assert "FAILED test_calc.py::test_divide" in output
