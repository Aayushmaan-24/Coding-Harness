import json
import sqlite3
import time
from pathlib import Path
import threading

_write_lock = threading.Lock()

DB_PATH = Path(__file__).resolve().parents[2] / "harness.db"


def _conn() -> sqlite3.Connection:
    conn = sqlite3.connect(DB_PATH, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")  # lets readers and a writer coexist
    return conn


def init_db() -> None:
    with _conn() as c:
        c.executescript(
            """
            CREATE TABLE IF NOT EXISTS runs (
                id          TEXT PRIMARY KEY,
                task        TEXT NOT NULL,
                status      TEXT NOT NULL,
                patch       TEXT NOT NULL DEFAULT '',
                created_at  REAL NOT NULL,
                finished_at REAL
            );
            CREATE TABLE IF NOT EXISTS events (
                run_id  TEXT NOT NULL,
                seq     INTEGER NOT NULL,
                payload TEXT NOT NULL,
                PRIMARY KEY (run_id, seq)
            );
            """
        )


def create_run(run_id: str, task: str) -> None:
    with _conn() as c:
        c.execute(
            "INSERT INTO runs (id, task, status, created_at) VALUES (?, ?, 'running', ?)",
            (run_id, task, time.time()),
        )


def add_event(run_id: str, event: dict) -> None:
    with _write_lock:
        with _conn() as c:
            c.execute(
                """INSERT INTO events (run_id, seq, payload)
                   VALUES (?, (SELECT COALESCE(MAX(seq), -1) + 1 FROM events WHERE run_id = ?), ?)""",
                (run_id, run_id, json.dumps(event)),
            )


def get_events(run_id: str, from_seq: int = 0) -> list[tuple[int, dict]]:
    with _conn() as c:
        rows = c.execute(
            "SELECT seq, payload FROM events WHERE run_id = ? AND seq >= ? ORDER BY seq",
            (run_id, from_seq),
        ).fetchall()
    return [(r["seq"], json.loads(r["payload"])) for r in rows]


def finish_run(run_id: str, status: str, patch: str = "") -> None:
    with _conn() as c:
        c.execute(
            "UPDATE runs SET status = ?, patch = ?, finished_at = ? WHERE id = ?",
            (status, patch, time.time(), run_id),
        )


def get_run(run_id: str) -> dict | None:
    with _conn() as c:
        row = c.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
    return dict(row) if row else None

def mark_interrupted() -> None:
    with _conn() as c:
        c.execute(
            "UPDATE runs SET status = 'error', finished_at = ? WHERE status = 'running'",
            (time.time(),),
        )