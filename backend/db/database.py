import json
import sqlite
import time
from pathlib import Path

DB_PATH = Path(__file__).resolve().parents[2] / "harness.db"

def conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    return conn

def init_db() -> None:
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY,
            tasks TEXT NOT NULL,
            status TEXT NOT NULL, -- running | done | error
            patch TEXT NOT NULL DEFAULT '',
            created_at REAL NOT NULL,
            finished_at REAL
            );

            CREATE TABLE IF NOT EXISTS events (
            run_id TEXT NOT NULL,
            seq INTEGER NOT NULL,
            payload TEXT NOT NULL, -- events as JSON
            PRIMARY KEY (run_id, seq)
            );
            """
        )

def create_run(run_id: str, task: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO runs (id, task, status, created_at) INTO (?, ?, 'running', ?)",
            (run_id, task, time.time()),
        )

