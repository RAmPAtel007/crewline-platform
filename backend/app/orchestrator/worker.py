"""
Durable job queue workers and the watchdog.

Background tasks are written to the `jobs` table and picked up here by a
bounded pool of worker threads. Jobs on the same repository run one at a time
(two agents must never edit one git tree concurrently); different repos run
in parallel up to WORKER_CONCURRENCY.

The watchdog runs alongside the workers and handles three failure modes:
  * dead worker   - a running job stops heartbeating: retry it from a clean
                    checkout (up to JOB_MAX_RETRIES), else fail it;
  * lost task     - a task marked RUNNING/PENDING that no live worker owns
                    (e.g. a synchronous run whose process died): fail it;
  * hung task     - a task running longer than TASK_TIMEOUT_SECONDS: fail it
                    and ask it to stop at its next safe point.

Workers run inside the API process by default (EMBEDDED_WORKERS=True), or on
their own with `python -m app.worker`.
"""
import json
import logging
import threading
import time
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional

from app.config import settings
from app.orchestrator.liveness import tracker
from app.orchestrator.store import get_store

logger = logging.getLogger("crewline.worker")

JobHandler = Callable[[Dict[str, Any], Dict[str, Any]], None]
HANDLERS: Dict[str, JobHandler] = {}

FINISHED_RETENTION_SECONDS = 7 * 24 * 3600


def register_handler(kind: str) -> Callable[[JobHandler], JobHandler]:
    def decorator(fn: JobHandler) -> JobHandler:
        HANDLERS[kind] = fn
        return fn
    return decorator


def _iso_to_epoch(value: Optional[str]) -> Optional[float]:
    if not value:
        return None
    try:
        return datetime.fromisoformat(value).timestamp()
    except ValueError:
        return None


class WorkerPool:
    def __init__(self) -> None:
        self._threads: List[threading.Thread] = []
        self._stop = threading.Event()
        self._wake = threading.Event()
        self._lock = threading.Lock()
        self._busy: Dict[str, Optional[str]] = {}

    # -------------------------------------------------------------- lifecycle
    @property
    def running(self) -> bool:
        return any(t.is_alive() for t in self._threads)

    def start(self) -> None:
        with self._lock:
            if self.running:
                return
            import app.orchestrator.runner  # noqa: F401  (registers job handlers)

            self._stop.clear()
            concurrency = max(1, settings.WORKER_CONCURRENCY)
            self._threads = [
                threading.Thread(target=self._worker_loop, args=(n,), name=f"crewline-worker-{n}", daemon=True)
                for n in range(concurrency)
            ]
            self._threads.append(
                threading.Thread(target=self._watchdog_loop, name="crewline-watchdog", daemon=True)
            )
            for t in self._threads:
                t.start()
            tracker.ensure_started()
            logger.info(f"Started {concurrency} worker(s) and the watchdog ({tracker.worker_id}).")

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        self._wake.set()
        deadline = time.time() + timeout
        for t in self._threads:
            t.join(max(0.0, deadline - time.time()))

    def notify(self) -> None:
        self._wake.set()

    def status(self) -> Dict[str, Any]:
        with self._lock:
            busy = {name: task for name, task in self._busy.items() if task}
        return {
            "running": self.running,
            "concurrency": max(1, settings.WORKER_CONCURRENCY),
            "busy": busy,
            "worker_id": tracker.worker_id,
        }

    # ---------------------------------------------------------------- workers
    def _worker_loop(self, n: int) -> None:
        name = f"{tracker.worker_id}/w{n}"
        while not self._stop.is_set():
            try:
                job = get_store().claim_job(name)
            except Exception as e:
                logger.error(f"Worker {n} could not claim a job: {e}")
                self._stop.wait(2)
                continue
            if job is None:
                self._wake.wait(1.0)
                self._wake.clear()
                continue
            self._run_job(name, job)

    def _run_job(self, name: str, job: Dict[str, Any]) -> None:
        handler = HANDLERS.get(job["kind"])
        store = get_store()
        with self._lock:
            self._busy[name] = job["task_id"]
        try:
            if handler is None:
                raise RuntimeError(f"No handler registered for job kind '{job['kind']}'")
            logger.info(f"{name} picked up {job['kind']} for {job['task_id']} (attempt {job['attempts']}).")
            with tracker.track(job["task_id"], job.get("convex_run_id")):
                handler(job, json.loads(job["payload"]))
            store.finish_job(job["id"], "done")
        except Exception as e:
            logger.error(f"Job {job['id']} ({job['task_id']}) crashed: {e}", exc_info=True)
            store.finish_job(job["id"], "failed", str(e))
            from app.orchestrator.runner import fail_task
            fail_task(job["task_id"], f"Worker error: {e}", clean_repo=False)
        finally:
            with self._lock:
                self._busy[name] = None
            self.notify()  # the repo this job held may unblock another job

    # --------------------------------------------------------------- watchdog
    def _watchdog_loop(self) -> None:
        while not self._stop.is_set():
            try:
                sweep()
            except Exception as e:
                logger.error(f"Watchdog sweep failed: {e}", exc_info=True)
            self._stop.wait(max(1, settings.WATCHDOG_INTERVAL_SECONDS))


def sweep(now: Optional[float] = None) -> Dict[str, List[str]]:
    """One watchdog pass. Returns the task ids acted on, by outcome."""
    from app.orchestrator import runner

    now = now or time.time()
    store = get_store()
    stale_cutoff = now - settings.HEARTBEAT_STALE_SECONDS
    result: Dict[str, List[str]] = {"retried": [], "failed": [], "timed_out": []}

    # 1. Dead workers: running jobs that stopped heartbeating.
    for job in store.stale_running_jobs(stale_cutoff):
        task_id = job["task_id"]
        if tracker.is_local(task_id):
            continue  # still running in this process; heartbeat just lagged
        store.clear_heartbeat(task_id)
        if job["attempts"] <= job["max_retries"]:
            store.requeue_job(job["id"], "Worker stopped heartbeating; retrying.")
            runner.mark_task_requeued(task_id, job["attempts"])
            result["retried"].append(task_id)
            logger.warning(f"Re-queued {task_id}: its worker stopped heartbeating (attempt {job['attempts']}).")
        else:
            msg = "The worker running this task stopped responding (backend restarted or crashed)."
            store.finish_job(job["id"], "failed", msg)
            runner.fail_task(task_id, msg, clean_repo=True)
            result["failed"].append(task_id)
            logger.warning(f"Failed {task_id}: worker died and no retries are left.")

    # 2. Lost tasks: RUNNING/PENDING with no queued/running job and no live heartbeat.
    for task_id in runner.TASKS_DB.keys_with_meta("RUNNING", "PENDING"):
        if tracker.is_local(task_id) or store.active_job_for_task(task_id):
            continue
        heartbeat = store.get_heartbeat(task_id)
        if heartbeat:
            last_seen = heartbeat["heartbeat_at"]
        else:
            try:
                last_seen = _iso_to_epoch(runner.TASKS_DB[task_id].created_at) or 0.0
            except KeyError:
                continue
        if last_seen < stale_cutoff:
            store.clear_heartbeat(task_id)
            runner.fail_task(
                task_id,
                "This task stopped making progress: the process running it is gone.",
                clean_repo=True,
            )
            result["failed"].append(task_id)
            logger.warning(f"Failed {task_id}: no live worker owns it.")

    # 3. Hung tasks: running past the timeout.
    timeout = settings.TASK_TIMEOUT_SECONDS
    for heartbeat in store.heartbeats_started_before(now - timeout):
        task_id = heartbeat["task_id"]
        if runner.CANCELLED_TASKS.reason(task_id) == "timeout":
            continue
        runner.handle_task_timeout(task_id)
        result["timed_out"].append(task_id)
        logger.warning(f"Task {task_id} exceeded {timeout}s; asked it to stop.")

    store.prune(FINISHED_RETENTION_SECONDS)
    return result


_pool: Optional[WorkerPool] = None
_pool_lock = threading.Lock()


def get_worker_pool() -> WorkerPool:
    global _pool
    if _pool is None:
        with _pool_lock:
            if _pool is None:
                _pool = WorkerPool()
    return _pool
