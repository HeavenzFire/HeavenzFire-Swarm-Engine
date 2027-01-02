"""Durable, local idempotency claims for swarm task dispatch.

SQLite-backed, stdlib-only, no network. Claims are unique by SHA-256 idempotency
key and survive process restarts. A claim is retained once dispatch is accepted.
"""
import os
import re
import sqlite3
import time
from pathlib import Path

_KEY_RE = re.compile(r"^[a-f0-9]{64}$")
_TASK_RE = re.compile(r"^[a-zA-Z0-9_.:-]{1,160}$")


class DedupeCache:
    """Persistent idempotency store. No automatic expiry: replay safety is durable."""

    def __init__(self, path):
        if path is None or str(path).strip() == "":
            raise ValueError("A persistent cache path is required.")
        self.path = str(Path(path).expanduser().resolve())
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._initialize()

    def _connect(self):
        conn = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        conn.execute("PRAGMA busy_timeout = 10000")
        conn.execute("PRAGMA synchronous = FULL")
        return conn

    def _initialize(self):
        with self._connect() as conn:
            conn.execute("PRAGMA journal_mode = WAL")
            conn.execute("""
                CREATE TABLE IF NOT EXISTS idempotency_claims (
                    idempotency_key TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    claimed_at REAL NOT NULL,
                    status TEXT NOT NULL CHECK(status IN ('accepted'))
                )
            """)
            conn.execute("PRAGMA user_version = 1")

    @staticmethod
    def _validate(key, task_id):
        if not isinstance(key, str) or not _KEY_RE.fullmatch(key):
            raise ValueError("idempotency_key must be a lowercase SHA-256 hex digest.")
        if not isinstance(task_id, str) or not _TASK_RE.fullmatch(task_id):
            raise ValueError("task_id must be 1-160 safe identifier characters.")

    def contains(self, key):
        self._validate(key, "lookup")
        with self._connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM idempotency_claims WHERE idempotency_key = ?",
                (key,),
            ).fetchone()
        return row is not None

    def claim(self, key, task_id):
        """Atomically claim a key. True means this caller won; false means replay."""
        self._validate(key, task_id)
        conn = self._connect()
        try:
            conn.execute("BEGIN IMMEDIATE")
            cursor = conn.execute(
                """INSERT OR IGNORE INTO idempotency_claims
                   (idempotency_key, task_id, claimed_at, status)
                   VALUES (?, ?, ?, 'accepted')""",
                (key, task_id, time.time()),
            )
            claimed = cursor.rowcount == 1
            conn.commit()
            return claimed
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def get(self, key):
        self._validate(key, "lookup")
        with self._connect() as conn:
            row = conn.execute(
                """SELECT task_id, claimed_at, status FROM idempotency_claims
                   WHERE idempotency_key = ?""",
                (key,),
            ).fetchone()
        if row is None:
            return None
        return {"task_id": row[0], "claimed_at": row[1], "status": row[2]}

    def __len__(self):
        with self._connect() as conn:
            return conn.execute("SELECT COUNT(*) FROM idempotency_claims").fetchone()[0]
