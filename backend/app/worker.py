"""
Run Crewline task workers in their own process.

    cd backend
    python -m app.worker

Set EMBEDDED_WORKERS=false for the API so only this process executes tasks;
the API then just queues them. Several worker processes can share one queue.
"""
import logging
import signal
import threading

from app.config import settings
from app.orchestrator.store import get_store
from app.orchestrator.worker import get_worker_pool


def main() -> None:
    logging.basicConfig(
        level=logging.INFO if settings.DEBUG else logging.WARNING,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )
    store = get_store()
    pool = get_worker_pool()
    pool.start()
    logging.getLogger("crewline.worker").info(f"Worker process ready (queue: {store.path}). Ctrl+C to stop.")

    stop = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda *_: stop.set())
    while not stop.wait(1.0):
        pass
    pool.stop()


if __name__ == "__main__":
    main()
