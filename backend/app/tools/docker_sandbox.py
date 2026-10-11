import sys
import shutil
import logging
import subprocess
from pathlib import Path
from typing import Tuple, Optional, List
from app.config import settings

logger = logging.getLogger("crewline.sandbox")


def is_docker_available(timeout_sec: float = 2.0) -> bool:
    """
    Checks if Docker CLI is installed and the Docker daemon is actively responding.
    Times out quickly so non-Docker systems experience zero perceptible latency.
    """
    docker_exe = shutil.which("docker")
    if not docker_exe:
        return False

    try:
        proc = subprocess.run(
            [docker_exe, "info", "--format", "{{.ServerVersion}}"],
            capture_output=True,
            text=True,
            timeout=timeout_sec,
        )
        return proc.returncode == 0 and bool(proc.stdout.strip())
    except (subprocess.TimeoutExpired, subprocess.SubprocessError, Exception) as e:
        logger.debug(f"Docker availability check failed: {e}")
        return False


def run_sandboxed_tests(
    repo_path: str,
    custom_command: Optional[List[str]] = None,
    timeout: Optional[int] = None,
) -> Tuple[bool, str, str]:
    """
    Executes tests within an isolated ephemeral Docker container if available,
    falling back to a local subprocess sandbox if Docker is unavailable.

    Returns:
        (test_passed: bool, output_log: str, runtime_mode: str)
        where runtime_mode is 'docker_sandbox' or 'local_subprocess'.
    """
    target_path = Path(repo_path).resolve()
    effective_timeout = timeout or settings.DOCKER_TIMEOUT_SECONDS

    # 1. Attempt Docker Sandbox Execution
    if settings.USE_DOCKER_SANDBOX and is_docker_available():
        try:
            logger.info(f"Executing test suite inside Docker sandbox ({settings.DOCKER_IMAGE})...")
            # Normalize path for Docker volume mounting
            abs_posix = target_path.as_posix()

            cmd_args = custom_command or ["python", "-m", "pytest", "-v", "--tb=short"]

            docker_cmd = [
                "docker",
                "run",
                "--rm",
                "-v",
                f"{abs_posix}:/workspace:rw",
                "-w",
                "/workspace",
                "--network",
                "none",
                "--memory",
                settings.DOCKER_MEMORY_LIMIT,
                "--cpus",
                str(settings.DOCKER_CPU_LIMIT),
                "--pids-limit",
                "100",
                settings.DOCKER_IMAGE,
            ] + cmd_args

            proc = subprocess.run(
                docker_cmd,
                capture_output=True,
                text=True,
                timeout=effective_timeout,
            )

            output = (proc.stdout + "\n" + proc.stderr).strip()

            # Exit code 0 (passed) or 5 (no tests collected)
            if proc.returncode in (0, 5):
                return True, f"[DOCKER SANDBOX ISOLATION ACTIVE]\n{output}", "docker_sandbox"
            elif proc.returncode == 1:
                # Tests executed in container and genuinely failed
                return False, f"[DOCKER SANDBOX ISOLATION ACTIVE]\n{output}", "docker_sandbox"
            else:
                # Docker daemon/image error (e.g. exit code 125, 127, image lacks pytest)
                # Gracefully fall back to local execution
                logger.warning(
                    f"Docker execution returned unexpected code {proc.returncode}. "
                    "Falling back to local subprocess sandbox."
                )
        except subprocess.TimeoutExpired:
            return False, f"Docker container timed out after {effective_timeout}s.", "docker_sandbox"
        except Exception as e:
            logger.warning(f"Docker sandbox failed to launch: {e}. Falling back to local runner.")

    # 2. Local Subprocess Sandbox Fallback
    logger.info("Executing tests via local subprocess environment.")
    try:
        local_cmd = custom_command or [sys.executable, "-m", "pytest", "-v", "--tb=short"]
        proc = subprocess.run(
            local_cmd,
            cwd=str(target_path),
            capture_output=True,
            text=True,
            timeout=effective_timeout,
        )
        output = (proc.stdout + "\n" + proc.stderr).strip()
        passed = proc.returncode in (0, 5)
        return passed, output, "local_subprocess"
    except subprocess.TimeoutExpired:
        return False, f"Test execution timed out after {effective_timeout} seconds.", "local_subprocess"
    except Exception as e:
        return False, f"Test execution encountered system error: {str(e)}", "local_subprocess"
