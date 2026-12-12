"""SQLite memory: one row per screened call, keyed by caller phone.

No real PII is committed to the repo — the mock candidate's phone is
+65 8000 0000. In production the caller number is the candidate's own
phone; store only what the hiring team needs to review the screen.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS calls (
    call_sid TEXT PRIMARY KEY,
    caller_phone TEXT,
    candidate_id TEXT,
    started_at REAL,
    ended_at REAL,
    answers_json TEXT,
    scores_json TEXT,
    recommendation TEXT,
    summary_path TEXT
);
"""


def init_db(db_path: Path) -> sqlite3.Connection:
    db_path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(db_path))
    conn.execute(SCHEMA)
    conn.commit()
    return conn


def save_call(conn: sqlite3.Connection, summary: dict, caller_phone: str,
              started_at: float, ended_at: float, summary_path: str) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO calls "
        "(call_sid, caller_phone, candidate_id, started_at, ended_at, "
        " answers_json, scores_json, recommendation, summary_path) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
        (
            summary["call_sid"],
            caller_phone,
            summary["candidate_id"],
            started_at,
            ended_at,
            json.dumps(summary["answers"]),
            json.dumps(summary["dimension_scores"]),
            summary["recommendation"],
            summary_path,
        ),
    )
    conn.commit()


def get_by_caller(conn: sqlite3.Connection, caller_phone: str) -> list[dict]:
    cur = conn.execute(
        "SELECT call_sid, candidate_id, recommendation, summary_path "
        "FROM calls WHERE caller_phone = ? ORDER BY started_at DESC",
        (caller_phone,),
    )
    return [
        {
            "call_sid": r[0],
            "candidate_id": r[1],
            "recommendation": r[2],
            "summary_path": r[3],
        }
        for r in cur.fetchall()
    ]


def get_summary(conn: sqlite3.Connection, call_sid: str) -> dict | None:
    cur = conn.execute(
        "SELECT answers_json, scores_json, recommendation FROM calls "
        "WHERE call_sid = ?",
        (call_sid,),
    )
    row = cur.fetchone()
    if row is None:
        return None
    return {
        "answers": json.loads(row[0]),
        "dimension_scores": json.loads(row[1]),
        "recommendation": row[2],
    }
