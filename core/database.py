"""SQLite storage: versioned migrations, transactions, integrity recovery, backup."""
from __future__ import annotations

import json
import logging
import sqlite3
import time
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

MIGRATIONS: list[str] = [
    """
    CREATE TABLE application_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL);
    CREATE TABLE system_snapshots (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, data TEXT NOT NULL);
    CREATE TABLE optimization_profiles (id INTEGER PRIMARY KEY, name TEXT UNIQUE NOT NULL,
        schema_version INTEGER NOT NULL, data TEXT NOT NULL);
    CREATE TABLE operations_history (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, module TEXT NOT NULL,
        target TEXT NOT NULL, old_value TEXT, new_value TEXT, restore_procedure TEXT,
        status TEXT NOT NULL DEFAULT 'applied');
    CREATE TABLE backups (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, kind TEXT NOT NULL, path TEXT NOT NULL);
    CREATE TABLE scan_results (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, data TEXT NOT NULL);
    CREATE TABLE driver_inventory (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, data TEXT NOT NULL);
    CREATE TABLE software_inventory (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, data TEXT NOT NULL);
    CREATE TABLE benchmark_results (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, name TEXT NOT NULL, data TEXT NOT NULL);
    CREATE TABLE notifications (id INTEGER PRIMARY KEY, ts TEXT NOT NULL, level TEXT NOT NULL,
        message TEXT NOT NULL, read INTEGER NOT NULL DEFAULT 0);
    CREATE TABLE cloud_cache (key TEXT PRIMARY KEY, value TEXT NOT NULL, expires_at REAL NOT NULL);
    """,
]
SCHEMA_VERSION = len(MIGRATIONS)


class Database:
    """Thin wrapper; opens, verifies (recovering from corruption) and migrates."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.recovered = False
        self.conn = self._open()
        self._migrate()

    def _open(self) -> sqlite3.Connection:
        try:
            conn = self._connect()
            if conn.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise sqlite3.DatabaseError("integrity check failed")
            return conn
        except sqlite3.DatabaseError:
            log.exception("Database corrupt; moving aside and recreating")
            self.path.replace(self.path.with_suffix(f".corrupt-{int(time.time())}"))
            self.recovered = True
            return self._connect()

    def _connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")
        return conn

    @property
    def version(self) -> int:
        return int(self.conn.execute("PRAGMA user_version").fetchone()[0])

    def _migrate(self) -> None:
        for v in range(self.version, SCHEMA_VERSION):
            self.conn.execute("BEGIN")
            try:
                for stmt in MIGRATIONS[v].split(";"):
                    if stmt.strip():
                        self.conn.execute(stmt)
                self.conn.execute(f"PRAGMA user_version={v + 1}")
                self.conn.execute("COMMIT")
            except sqlite3.Error:
                self.conn.execute("ROLLBACK")
                raise

    def close(self) -> None:
        self.conn.close()

    def backup(self, dest: Path) -> None:
        """Consistent copy using SQLite's online backup API."""
        dest.parent.mkdir(parents=True, exist_ok=True)
        target = sqlite3.connect(dest)
        try:
            self.conn.backup(target)
        finally:
            target.close()

    # --- settings ---
    def set_setting(self, key: str, value: Any) -> None:
        self.conn.execute("INSERT INTO application_settings(key,value) VALUES(?,?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value", (key, json.dumps(value)))

    def get_setting(self, key: str, default: Any = None) -> Any:
        row = self.conn.execute("SELECT value FROM application_settings WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row else default

    # --- operations ---
    def add_operation(self, module: str, target: str, old: str | None, new: str | None,
                      restore: str | None = None) -> int:
        cur = self.conn.execute(
            "INSERT INTO operations_history(ts,module,target,old_value,new_value,restore_procedure) "
            "VALUES(datetime('now'),?,?,?,?,?)", (module, target, old, new, restore))
        return int(cur.lastrowid or 0)

    def operations(self, status: str | None = None) -> list[sqlite3.Row]:
        q = "SELECT * FROM operations_history" + (" WHERE status=?" if status else "") + " ORDER BY id DESC"
        return self.conn.execute(q, (status,) if status else ()).fetchall()

    def set_operation_status(self, op_id: int, status: str) -> None:
        self.conn.execute("UPDATE operations_history SET status=? WHERE id=?", (status, op_id))

    # --- cloud cache with expiry ---
    def cache_put(self, key: str, value: Any, ttl_s: float) -> None:
        self.conn.execute("INSERT INTO cloud_cache(key,value,expires_at) VALUES(?,?,?) "
                          "ON CONFLICT(key) DO UPDATE SET value=excluded.value, expires_at=excluded.expires_at",
                          (key, json.dumps(value), time.time() + ttl_s))

    def cache_get(self, key: str) -> Any | None:
        row = self.conn.execute("SELECT value, expires_at FROM cloud_cache WHERE key=?", (key,)).fetchone()
        return json.loads(row[0]) if row and row[1] > time.time() else None
