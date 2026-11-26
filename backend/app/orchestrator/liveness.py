"""
Heartbeats for tasks this process is executing.

Every task that runs (queued or synchronous) is wrapped in `track()`. A
background thread then records a heartbeat for each tracked task in the
durable store every HEARTBEAT_INTERVAL_SECONDS, and pings Convex for the
matching runs (plus queued ones) every CONVEX_HEARTBEAT_INTERVAL_SECONDS.
The watchdog uses the store heartbeats to spot dead workers and hung tasks;
the Convex cron uses the Convex ones when the whole backend is gone.
"""
import logging
import os
import socket
import threading
import time
import uuid
from contextlib import contextmanager
from typing import Dict, Iterator, List, Optional

from app.config import settings
from app.db.convex_client import convex_service
from app.orchestrator.store import get_store

logger = logging.getLogger("crewline.liveness")


class LivenessTracker:
    def __init__(self) -> None:
        self.worker_id = f"{socket.gethostname()}:{os.getpid()}:{uuid.uuid4().hex[:6]}"
        self._active: Dict[str, Dict[str, object]] = {}
        self._lock = threading.Lock()
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self._last_convex_beat = 0.0

    # --------------------------------------------------------------- tracking
    @contextmanager
    def track(self, task_id: str, convex_run_id: Optional[str] = None) -> Iterator[None]:
        """Mark task_id as running in this process for the duration of the block."""
        with self._lock:
            entry = self._active.get(task_id)
            first = entry is None
            if first:
                entry = {"convex_run_id": convex_run_id, "depth": 0}
                self._active[task_id] = entry
            entry["depth"] = int(entry["depth"]) + 1
            if convex_run_id and not entry.get("convex_run_id"):
                entry["convex_run_id"] = convex_run_id
        if first:
            try:
                get_store().heartbeat_tasks([task_id], self.worker_id)
            except Exception as e:
                logger.warning(f"Could not record heartbeat for {task_id}: {e}")
            if convex_run_id:
                convex_service.record_heartbeats([convex_run_id], self.worker_id)
        self.ensure_started()
        try:
            yield
        finally:
            with self._lock:
                entry = self._active.get(task_id)
                last = False
                if entry is not None:
                    entry["depth"] = int(entry["depth"]) - 1
                    if int(entry["depth"]) <= 0:
                        self._active.pop(task_id, None)
                        last = True
            if last:
                try:
                    get_store().clear_heartbeat(task_id)
                except Exception as e:
                    logger.warning(f"Could not clear heartbeat for {task_id}: {e}")

    def is_local(self, task_id: str) -> bool:
        with self._lock:
            return task_id in self._active

    def active_task_ids(self) -> List[str]:
        with self._lock:
            return list(self._active)

    # ----------------------------------------------------------------- thread
    def ensure_started(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._stop.clear()
            self._thread = threading.Thread(target=self._loop, name="crewline-heartbeat", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _loop(self) -> None:
        while not self._stop.wait(max(1, settings.HEARTBEAT_INTERVAL_SECONDS)):
            try:
                self.beat()
            except Exception as e:
                logger.warning(f"Heartbeat loop error: {e}")

    def beat(self) -> None:
        with self._lock:
            task_ids = list(self._active)
            run_ids = [str(e["convex_run_id"]) for e in self._active.values() if e.get("convex_run_id")]
        if task_ids:
            get_store().heartbeat_tasks(task_ids, self.worker_id)

        now = time.time()
        if now - self._last_convex_beat >= settings.CONVEX_HEARTBEAT_INTERVAL_SECONDS:
            self._last_convex_beat = now
            try:
                run_ids += get_store().queued_convex_run_ids()
            except Exception as e:
                logger.warning(f"Could not read queued runs for Convex heartbeat: {e}")
            unique = list(dict.fromkeys(run_ids))
            if unique:
                convex_service.record_heartbeats(unique, self.worker_id)


tracker = LivenessTracker()
