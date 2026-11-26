"""
Durable orchestration store backed by SQLite.

Everything the orchestrator needs to survive a backend restart lives here:
task responses, agent state, workspace sessions, stop requests, task
heartbeats and the job queue.

SQLite fits because agents edit repositories on this machine, so the workers
that run them must live here too. It needs no extra service, and its file
locking lets the API process and standalone worker processes share one queue.
"""
import hashlib
import json
import logging
import os
import sqlite3
import threading
import time
import uuid
from collections.abc import MutableMapping, MutableSet
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Tuple

logger = logging.getLogger("crewline.store")

TERMINAL_JOB_STATUSES = ("done", "failed", "cancelled")

_SCHEMA = """
CREATE TABLE IF NOT EXISTS kv (
    kind TEXT NOT NULL,
    key TEXT NOT NULL,
    value TEXT NOT NULL,
    meta TEXT,
    version INTEGER NOT NULL DEFAULT 1,
    updated_at REAL NOT NULL,
    PRIMARY KEY (kind, key)
);
CREATE INDEX IF NOT EXISTS kv_by_meta ON kv (kind, meta);

CREATE TABLE IF NOT EXISTS jobs (
    id TEXT PRIMARY KEY,
    kind TEXT NOT NULL,
    task_id TEXT NOT NULL,
    convex_run_id TEXT,
    session_id TEXT,
    repo_key TEXT NOT NULL,
    payload TEXT NOT NULL,
    status TEXT NOT NULL,
    attempts INTEGER NOT NULL DEFAULT 0,
    max_retries INTEGER NOT NULL DEFAULT 0,
    worker_id TEXT,
    created_at REAL NOT NULL,
    started_at REAL,
    heartbeat_at REAL,
    finished_at REAL,
    error TEXT
);
CREATE INDEX IF NOT EXISTS jobs_by_status ON jobs (status, created_at);
CREATE INDEX IF NOT EXISTS jobs_by_task ON jobs (task_id);

CREATE TABLE IF NOT EXISTS heartbeats (
    task_id TEXT PRIMARY KEY,
    worker_id TEXT NOT NULL,
    started_at REAL NOT NULL,
    heartbeat_at REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS cancellations (
    key TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    created_at REAL NOT NULL
);
"""


def default_state_db_path() -> str:
    """Per-checkout database outside the repo (and outside OneDrive-style synced
    folders, which can corrupt a live SQLite file)."""
    backend_dir = Path(__file__).resolve().parents[2]
    base = (
        os.environ.get("LOCALAPPDATA")
        or os.environ.get("XDG_STATE_HOME")
        or str(Path.home() / ".local" / "state")
    )
    digest = hashlib.sha1(str(backend_dir).lower().encode("utf-8")).hexdigest()[:8]
    return str(Path(base) / "Crewline" / digest / "crewline.db")


def repo_key_for(repo_path: str) -> str:
    """Normalized key used to run at most one job per repository at a time."""
    raw = (repo_path or "").strip()
    if not raw or raw.startswith(("http://", "https://", "git@")):
        return raw or "<no-repo>"
    return os.path.normcase(os.path.abspath(raw))


class Store:
    def __init__(self, path: str):
        self.path = path
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        self._local = threading.local()
        conn = self._conn()
        conn.executescript(_SCHEMA)

    # ------------------------------------------------------------------ infra
    def _conn(self) -> sqlite3.Connection:
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(self.path, timeout=30, isolation_level=None)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA journal_mode=WAL")
            conn.execute("PRAGMA synchronous=NORMAL")
            conn.execute("PRAGMA busy_timeout=30000")
            self._local.conn = conn
        return conn

    def _write(self, fn: Callable[[sqlite3.Connection], Any]) -> Any:
        """Run fn inside an IMMEDIATE transaction (serialized across processes)."""
        conn = self._conn()
        conn.execute("BEGIN IMMEDIATE")
        try:
            result = fn(conn)
            conn.execute("COMMIT")
            return result
        except BaseException:
            conn.execute("ROLLBACK")
            raise

    # --------------------------------------------------------------------- kv
    def kv_version(self, kind: str, key: str) -> Optional[int]:
        row = self._conn().execute(
            "SELECT version FROM kv WHERE kind=? AND key=?", (kind, key)
        ).fetchone()
        return row["version"] if row else None

    def kv_get(self, kind: str, key: str) -> Optional[Tuple[str, int]]:
        row = self._conn().execute(
            "SELECT value, version FROM kv WHERE kind=? AND key=?", (kind, key)
        ).fetchone()
        return (row["value"], row["version"]) if row else None

    def kv_put(self, kind: str, key: str, value: str, meta: Optional[str] = None) -> int:
        row = self._conn().execute(
            """
            INSERT INTO kv (kind, key, value, meta, version, updated_at)
            VALUES (?, ?, ?, ?, 1, ?)
            ON CONFLICT (kind, key) DO UPDATE SET
                value = excluded.value,
                meta = excluded.meta,
                version = kv.version + 1,
                updated_at = excluded.updated_at
            RETURNING version
            """,
            (kind, key, value, meta, time.time()),
        ).fetchone()
        return row["version"]

    def kv_delete(self, kind: str, key: str) -> bool:
        cur = self._conn().execute("DELETE FROM kv WHERE kind=? AND key=?", (kind, key))
        return cur.rowcount > 0

    def kv_keys(self, kind: str) -> List[str]:
        rows = self._conn().execute(
            "SELECT key FROM kv WHERE kind=? ORDER BY updated_at", (kind,)
        ).fetchall()
        return [r["key"] for r in rows]

    def kv_keys_with_meta(self, kind: str, metas: Tuple[str, ...]) -> List[str]:
        marks = ",".join("?" * len(metas))
        rows = self._conn().execute(
            f"SELECT key FROM kv WHERE kind=? AND meta IN ({marks})", (kind, *metas)
        ).fetchall()
        return [r["key"] for r in rows]

    def kv_count(self, kind: str) -> int:
        return self._conn().execute("SELECT COUNT(*) FROM kv WHERE kind=?", (kind,)).fetchone()[0]

    def kv_clear(self, kind: str) -> None:
        self._conn().execute("DELETE FROM kv WHERE kind=?", (kind,))

    # ---------------------------------------------------------- cancellations
    def cancel_request(self, key: str, reason: str) -> None:
        self._conn().execute(
            """
            INSERT INTO cancellations (key, reason, created_at) VALUES (?, ?, ?)
            ON CONFLICT (key) DO UPDATE SET reason = excluded.reason, created_at = excluded.created_at
            """,
            (key, reason, time.time()),
        )

    def cancel_reason(self, key: str) -> Optional[str]:
        row = self._conn().execute("SELECT reason FROM cancellations WHERE key=?", (key,)).fetchone()
        return row["reason"] if row else None

    def cancel_discard(self, key: str) -> None:
        self._conn().execute("DELETE FROM cancellations WHERE key=?", (key,))

    def cancel_keys(self) -> List[str]:
        return [r["key"] for r in self._conn().execute("SELECT key FROM cancellations").fetchall()]

    def cancel_clear(self) -> None:
        self._conn().execute("DELETE FROM cancellations")

    # ------------------------------------------------------------- heartbeats
    def heartbeat_tasks(self, task_ids: List[str], worker_id: str) -> None:
        if not task_ids:
            return
        now = time.time()

        def _beat(conn: sqlite3.Connection) -> None:
            for task_id in task_ids:
                conn.execute(
                    """
                    INSERT INTO heartbeats (task_id, worker_id, started_at, heartbeat_at)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT (task_id) DO UPDATE SET
                        worker_id = excluded.worker_id,
                        heartbeat_at = excluded.heartbeat_at
                    """,
                    (task_id, worker_id, now, now),
                )
            marks = ",".join("?" * len(task_ids))
            conn.execute(
                f"UPDATE jobs SET heartbeat_at=? WHERE status='running' AND task_id IN ({marks})",
                (now, *task_ids),
            )

        self._write(_beat)

    def get_heartbeat(self, task_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn().execute("SELECT * FROM heartbeats WHERE task_id=?", (task_id,)).fetchone()
        return dict(row) if row else None

    def clear_heartbeat(self, task_id: str) -> None:
        self._conn().execute("DELETE FROM heartbeats WHERE task_id=?", (task_id,))

    def heartbeats_started_before(self, cutoff: float) -> List[Dict[str, Any]]:
        rows = self._conn().execute(
            "SELECT * FROM heartbeats WHERE started_at < ?", (cutoff,)
        ).fetchall()
        return [dict(r) for r in rows]

    # ------------------------------------------------------------------- jobs
    def enqueue_job(
        self,
        kind: str,
        task_id: str,
        payload: Dict[str, Any],
        repo_path: str,
        convex_run_id: Optional[str] = None,
        session_id: Optional[str] = None,
        max_retries: int = 0,
    ) -> str:
        job_id = f"job-{uuid.uuid4().hex[:12]}"
        self._conn().execute(
            """
            INSERT INTO jobs (id, kind, task_id, convex_run_id, session_id, repo_key, payload,
                              status, attempts, max_retries, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, 'queued', 0, ?, ?)
            """,
            (
                job_id, kind, task_id, convex_run_id, session_id, repo_key_for(repo_path),
                json.dumps(payload, default=json_default), max(0, int(max_retries)), time.time(),
            ),
        )
        return job_id

    def claim_job(self, worker_id: str) -> Optional[Dict[str, Any]]:
        """Atomically take the oldest queued job whose repo has no running job."""
        def _claim(conn: sqlite3.Connection) -> Optional[Dict[str, Any]]:
            row = conn.execute(
                """
                SELECT * FROM jobs
                WHERE status = 'queued'
                  AND repo_key NOT IN (SELECT repo_key FROM jobs WHERE status = 'running')
                ORDER BY created_at, rowid
                LIMIT 1
                """
            ).fetchone()
            if row is None:
                return None
            now = time.time()
            conn.execute(
                """
                UPDATE jobs SET status='running', worker_id=?, attempts=attempts+1,
                                started_at=?, heartbeat_at=?, error=NULL
                WHERE id=?
                """,
                (worker_id, now, now, row["id"]),
            )
            job = dict(row)
            job.update(status="running", worker_id=worker_id, attempts=row["attempts"] + 1,
                       started_at=now, heartbeat_at=now)
            return job

        return self._write(_claim)

    def finish_job(self, job_id: str, status: str, error: Optional[str] = None) -> None:
        self._conn().execute(
            "UPDATE jobs SET status=?, error=?, finished_at=? WHERE id=?",
            (status, error, time.time(), job_id),
        )

    def requeue_job(self, job_id: str, error: str) -> None:
        self._conn().execute(
            "UPDATE jobs SET status='queued', worker_id=NULL, heartbeat_at=NULL, error=? WHERE id=?",
            (error, job_id),
        )

    def get_job(self, job_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn().execute("SELECT * FROM jobs WHERE id=?", (job_id,)).fetchone()
        return dict(row) if row else None

    def active_job_for_task(self, task_id: str) -> Optional[Dict[str, Any]]:
        row = self._conn().execute(
            "SELECT * FROM jobs WHERE task_id=? AND status IN ('queued','running') "
            "ORDER BY created_at DESC LIMIT 1",
            (task_id,),
        ).fetchone()
        return dict(row) if row else None

    def cancel_queued_jobs(
        self,
        task_id: Optional[str] = None,
        convex_run_id: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> List[Dict[str, Any]]:
        clauses, params = [], []
        for column, value in (("task_id", task_id), ("convex_run_id", convex_run_id), ("session_id", session_id)):
            if value:
                clauses.append(f"{column} = ?")
                params.append(value)
        if not clauses:
            return []

        def _cancel(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
            where = f"status = 'queued' AND ({' OR '.join(clauses)})"
            rows = [dict(r) for r in conn.execute(f"SELECT * FROM jobs WHERE {where}", params).fetchall()]
            if rows:
                conn.execute(
                    f"UPDATE jobs SET status='cancelled', finished_at=?, error='Stopped before it started.' WHERE {where}",
                    (time.time(), *params),
                )
            return rows

        return self._write(_cancel)

    def stale_running_jobs(self, cutoff: float) -> List[Dict[str, Any]]:
        rows = self._conn().execute(
            "SELECT * FROM jobs WHERE status='running' AND COALESCE(heartbeat_at, started_at) < ?",
            (cutoff,),
        ).fetchall()
        return [dict(r) for r in rows]

    def queued_convex_run_ids(self) -> List[str]:
        rows = self._conn().execute(
            "SELECT DISTINCT convex_run_id FROM jobs WHERE status='queued' AND convex_run_id IS NOT NULL"
        ).fetchall()
        return [r["convex_run_id"] for r in rows]

    def job_stats(self) -> Dict[str, int]:
        rows = self._conn().execute("SELECT status, COUNT(*) AS n FROM jobs GROUP BY status").fetchall()
        stats = {"queued": 0, "running": 0, "done": 0, "failed": 0, "cancelled": 0}
        stats.update({r["status"]: r["n"] for r in rows})
        return stats

    def prune(self, older_than_seconds: float) -> None:
        cutoff = time.time() - older_than_seconds
        conn = self._conn()
        conn.execute(
            "DELETE FROM jobs WHERE status IN ('done','failed','cancelled') AND finished_at < ?", (cutoff,)
        )
        conn.execute("DELETE FROM cancellations WHERE created_at < ?", (cutoff,))


# ---------------------------------------------------------------- singleton
_store: Optional[Store] = None
_store_generation = 0
_store_lock = threading.Lock()


def get_store() -> Store:
    global _store, _store_generation
    if _store is None:
        with _store_lock:
            if _store is None:
                from app.config import settings
                path = settings.STATE_DB_PATH or default_state_db_path()
                _store = Store(path)
                _store_generation += 1
                logger.info(f"Durable task store: {path}")
    return _store


def configure_store(path: str) -> Store:
    """Point the orchestrator at a different database (used by tests)."""
    global _store, _store_generation
    with _store_lock:
        _store = Store(path)
        _store_generation += 1
    return _store


def store_generation() -> int:
    return _store_generation


# ------------------------------------------------------------------ helpers
def json_default(value: Any) -> Any:
    if isinstance(value, (set, frozenset, tuple)):
        return list(value)
    if isinstance(value, Path):
        return str(value)
    if hasattr(value, "model_dump"):
        return value.model_dump()
    return str(value)


class PersistentDict(MutableMapping):
    """dict-like view of one `kind` of rows in the kv table.

    Values are cached per process and re-read only when the stored version
    changes (another process wrote it), so in-process object identity holds.
    Mutating a value in place does not persist it: call save(key) afterwards.
    """

    def __init__(
        self,
        kind: str,
        encode: Callable[[Any], Tuple[str, Optional[str]]],
        decode: Callable[[str], Any],
    ):
        self._kind = kind
        self._encode = encode
        self._decode = decode
        self._cache: Dict[str, Tuple[Any, int]] = {}
        self._generation = -1
        self._lock = threading.RLock()

    def _store(self) -> Store:
        store = get_store()
        if self._generation != store_generation():
            self._cache.clear()
            self._generation = store_generation()
        return store

    def __getitem__(self, key: str) -> Any:
        key = str(key)
        with self._lock:
            store = self._store()
            version = store.kv_version(self._kind, key)
            if version is None:
                self._cache.pop(key, None)
                raise KeyError(key)
            cached = self._cache.get(key)
            if cached is not None and cached[1] == version:
                return cached[0]
            raw = store.kv_get(self._kind, key)
            if raw is None:
                raise KeyError(key)
            value = self._decode(raw[0])
            self._cache[key] = (value, raw[1])
            return value

    def __setitem__(self, key: str, value: Any) -> None:
        key = str(key)
        with self._lock:
            encoded, meta = self._encode(value)
            version = self._store().kv_put(self._kind, key, encoded, meta)
            self._cache[key] = (value, version)

    def __delitem__(self, key: str) -> None:
        key = str(key)
        with self._lock:
            removed = self._store().kv_delete(self._kind, key)
            self._cache.pop(key, None)
            if not removed:
                raise KeyError(key)

    def __contains__(self, key: object) -> bool:
        return self._store().kv_version(self._kind, str(key)) is not None

    def __iter__(self) -> Iterator[str]:
        return iter(self._store().kv_keys(self._kind))

    def __len__(self) -> int:
        return self._store().kv_count(self._kind)

    def items(self) -> List[Tuple[str, Any]]:  # type: ignore[override]
        out = []
        for key in self._store().kv_keys(self._kind):
            try:
                out.append((key, self[key]))
            except KeyError:
                continue
        return out

    def values(self) -> List[Any]:  # type: ignore[override]
        return [value for _, value in self.items()]

    def keys_with_meta(self, *metas: str) -> List[str]:
        return self._store().kv_keys_with_meta(self._kind, metas)

    def save(self, key: str) -> None:
        """Persist in-place changes made to the cached value for key."""
        key = str(key)
        with self._lock:
            cached = self._cache.get(key)
            if cached is not None:
                self[key] = cached[0]

    def clear(self) -> None:
        with self._lock:
            self._store().kv_clear(self._kind)
            self._cache.clear()


class CancellationSet(MutableSet):
    """Persistent set of task ids / run ids / session ids that were told to stop."""

    def __contains__(self, key: object) -> bool:
        return bool(key) and get_store().cancel_reason(str(key)) is not None

    def __iter__(self) -> Iterator[str]:
        return iter(get_store().cancel_keys())

    def __len__(self) -> int:
        return len(get_store().cancel_keys())

    def add(self, key: str, reason: str = "user") -> None:  # type: ignore[override]
        if key:
            get_store().cancel_request(str(key), reason)

    def discard(self, key: str) -> None:  # type: ignore[override]
        if key:
            get_store().cancel_discard(str(key))

    def reason(self, *keys: Optional[str]) -> Optional[str]:
        store = get_store()
        for key in keys:
            if key:
                found = store.cancel_reason(str(key))
                if found:
                    return found
        return None

    def clear(self) -> None:
        get_store().cancel_clear()
