from __future__ import annotations

from pathlib import Path as _LayoutPath
import sys as _LayoutSys
_PROJECT_ROOT = next(p for p in _LayoutPath(__file__).resolve().parents if (p / "code/01_host").is_dir())
_LayoutSys.path[:0] = [str(_PROJECT_ROOT / "code/01_host"), str(_PROJECT_ROOT / "models/training")]

import json
from contextlib import closing
import queue
import sqlite3
import threading
import time
from pathlib import Path
from typing import Any, Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions(
  session_id INTEGER PRIMARY KEY,
  started_us INTEGER NOT NULL,
  ended_us INTEGER,
  complete INTEGER NOT NULL DEFAULT 0,
  config_version INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS samples(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER NOT NULL,
  frame_id INTEGER NOT NULL,
  timestamp_us INTEGER NOT NULL,
  validity TEXT NOT NULL,
  score REAL,
  level TEXT,
  confidence REAL,
  trend REAL,
  fpga_latency_ms REAL,
  e2e_latency_ms REAL,
  job_id INTEGER,
  config_version INTEGER,
  capture_timestamp_us INTEGER,
  received_timestamp_us INTEGER,
  logits_json TEXT,
  probabilities_json TEXT,
  result_json TEXT,
  UNIQUE(session_id, frame_id)
);
CREATE INDEX IF NOT EXISTS idx_samples_session_time ON samples(session_id, timestamp_us);
CREATE TABLE IF NOT EXISTS events(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  session_id INTEGER,
  timestamp_us INTEGER NOT NULL,
  severity TEXT NOT NULL,
  code TEXT NOT NULL,
  details_json TEXT NOT NULL
);
"""

class AsyncStorage:
    def __init__(self, path: str | Path, queue_depth: int = 1024):
        self.path = str(path)
        self.queue: queue.Queue[tuple[str, tuple[Any, ...]]] = queue.Queue(maxsize=queue_depth)
        self.stop_event = threading.Event()
        self.thread: Optional[threading.Thread] = None
        self.last_error: Optional[str] = None
        self.dropped_writes = 0
        self._init_db()

    def _init_db(self) -> None:
        Path(self.path).expanduser().resolve().parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db:
            db.executescript(SCHEMA)
            self._migrate_samples(db)
            db.commit()

    @staticmethod
    def _migrate_samples(db: sqlite3.Connection) -> None:
        existing = {row[1] for row in db.execute("PRAGMA table_info(samples)")}
        additions = {
            "job_id": "INTEGER", "config_version": "INTEGER",
            "capture_timestamp_us": "INTEGER", "received_timestamp_us": "INTEGER",
            "logits_json": "TEXT", "probabilities_json": "TEXT", "result_json": "TEXT",
        }
        for name, sql_type in additions.items():
            if name not in existing:
                db.execute(f"ALTER TABLE samples ADD COLUMN {name} {sql_type}")

    def start(self) -> None:
        if self.thread and self.thread.is_alive():
            return
        self.stop_event.clear()
        self.thread = threading.Thread(target=self._writer, name="sqlite-writer", daemon=True)
        self.thread.start()

    def close(self) -> bool:
        self.stop_event.set()
        if self.thread:
            self.thread.join(timeout=2.0)
        if self.thread and self.thread.is_alive():
            self.last_error = "SQLite writer shutdown timed out"
            return False
        return self.last_error is None and self.dropped_writes == 0

    def _put(self, sql: str, args: tuple[Any, ...], *, critical: bool = False) -> bool:
        try:
            self.queue.put((sql, args), timeout=0.05 if critical else 0)
            return True
        except queue.Full:
            self.dropped_writes += 1
            return False

    def start_session(self, session_id: int, config_version: int, started_us: Optional[int] = None) -> bool:
        return self._put(
            "INSERT OR REPLACE INTO sessions(session_id,started_us,ended_us,complete,config_version) VALUES(?,?,?,?,?)",
            (session_id, started_us or time.time_ns() // 1000, None, 0, config_version), critical=True,
        )

    def end_session(self, session_id: int, complete: bool = True, ended_us: Optional[int] = None) -> bool:
        return self._put(
            "UPDATE sessions SET ended_us=?, complete=? WHERE session_id=?",
            (ended_us or time.time_ns() // 1000, int(complete), session_id), critical=True,
        )

    def add_sample(self, session_id: int, frame_id: int, timestamp_us: int, result: dict, *,
                   config_version: Optional[int] = None,
                   capture_timestamp_us: Optional[int] = None,
                   received_timestamp_us: Optional[int] = None) -> bool:
        return self._put(
            """INSERT OR REPLACE INTO samples(
               session_id,frame_id,timestamp_us,validity,score,level,confidence,trend,
               fpga_latency_ms,e2e_latency_ms,job_id,config_version,capture_timestamp_us,
               received_timestamp_us,logits_json,probabilities_json,result_json
               ) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (session_id, frame_id, timestamp_us, result.get("validity", "ERROR"), result.get("score"),
             result.get("level"), result.get("confidence"), result.get("trend"),
             result.get("fpga_latency_ms"), result.get("e2e_latency_ms"), result.get("job_id"),
             config_version, capture_timestamp_us, received_timestamp_us,
             json.dumps(result.get("logits"), separators=(",", ":")) if "logits" in result else None,
             json.dumps(result.get("probabilities"), separators=(",", ":")) if "probabilities" in result else None,
             json.dumps(result, separators=(",", ":"))),
        )

    def add_event(self, session_id: Optional[int], severity: str, code: str, details: dict,
                  timestamp_us: Optional[int] = None) -> bool:
        return self._put(
            "INSERT INTO events(session_id,timestamp_us,severity,code,details_json) VALUES(?,?,?,?,?)",
            (session_id, timestamp_us or time.time_ns() // 1000, severity, code,
             json.dumps(details, separators=(",", ":"))), critical=severity.upper() == "CRITICAL",
        )

    def history(self, session_id: int, limit: int = 500) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT * FROM samples WHERE session_id=? ORDER BY timestamp_us DESC LIMIT ?",
                (session_id, max(1, min(limit, 5000))),
            ).fetchall()
        return [dict(row) for row in reversed(rows)]

    def sessions(self, limit: int = 100) -> list[dict]:
        with closing(sqlite3.connect(self.path)) as db:
            db.row_factory = sqlite3.Row
            rows = db.execute(
                "SELECT *, CASE WHEN complete=1 THEN 0 ELSE 1 END AS incomplete FROM sessions ORDER BY started_us DESC LIMIT ?",
                (max(1, min(limit, 1000)),),
            ).fetchall()
        return [dict(row) for row in rows]

    def flush(self, timeout: float = 2.0) -> bool:
        deadline = time.monotonic() + timeout
        with self.queue.all_tasks_done:
            while self.queue.unfinished_tasks:
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return False
                self.queue.all_tasks_done.wait(remaining)
        return self.last_error is None and self.dropped_writes == 0

    def _writer(self) -> None:
        try:
            db = sqlite3.connect(self.path)
            db.executescript(SCHEMA)
            self._migrate_samples(db)
        except sqlite3.Error as exc:
            self.last_error = str(exc)
            return
        try:
            while not self.stop_event.is_set() or not self.queue.empty():
                try:
                    sql, args = self.queue.get(timeout=0.1)
                except queue.Empty:
                    continue
                try:
                    db.execute(sql, args)
                    db.commit()
                except sqlite3.Error as exc:
                    self.last_error = str(exc)
                    db.rollback()
                finally:
                    self.queue.task_done()
        finally:
            db.close()
