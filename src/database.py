"""SQLite tracker — records every application so we never double-apply."""
import sqlite3
import json
from datetime import datetime
from pathlib import Path
from typing import Optional, List, Dict

DB_PATH = Path(__file__).parent.parent / "data" / "applications.db"


def init_db():
    DB_PATH.parent.mkdir(exist_ok=True)
    conn = _connect()
    conn.execute("""
        CREATE TABLE IF NOT EXISTS applications (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            job_id      TEXT NOT NULL,
            portal      TEXT NOT NULL,
            profile     TEXT NOT NULL,
            job_title   TEXT,
            company     TEXT,
            location    TEXT,
            pay_rate    TEXT,
            job_url     TEXT,
            status      TEXT DEFAULT 'applied',   -- applied | failed | skipped
            applied_at  TEXT,
            notes       TEXT,
            raw_data    TEXT,
            UNIQUE(job_id, portal)
        )
    """)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS run_stats (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            run_at      TEXT,
            total_found INTEGER DEFAULT 0,
            total_applied INTEGER DEFAULT 0,
            total_skipped INTEGER DEFAULT 0,
            total_failed  INTEGER DEFAULT 0
        )
    """)
    conn.commit()
    conn.close()


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def already_applied(job_id: str, portal: str) -> bool:
    """Only returns True if we successfully applied (not just skipped/filtered)."""
    conn = _connect()
    row = conn.execute(
        "SELECT id FROM applications WHERE job_id=? AND portal=? AND status='applied'",
        (job_id, portal)
    ).fetchone()
    conn.close()
    return row is not None


def record_application(
    job_id: str,
    portal: str,
    profile: str,
    job_title: str,
    company: str,
    location: str,
    pay_rate: str,
    job_url: str,
    status: str = "applied",
    notes: str = "",
    raw_data: dict = None,
):
    conn = _connect()
    try:
        conn.execute("""
            INSERT OR REPLACE INTO applications
            (job_id, portal, profile, job_title, company, location,
             pay_rate, job_url, status, applied_at, notes, raw_data)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?)
        """, (
            job_id, portal, profile, job_title, company, location,
            pay_rate, job_url, status, datetime.utcnow().isoformat(),
            notes, json.dumps(raw_data or {})
        ))
        conn.commit()
    finally:
        conn.close()


def get_stats() -> Dict:
    conn = _connect()
    rows = conn.execute("""
        SELECT status, COUNT(*) as cnt FROM applications GROUP BY status
    """).fetchall()
    conn.close()
    return {r["status"]: r["cnt"] for r in rows}


def get_recent_applications(limit: int = 20) -> List[Dict]:
    conn = _connect()
    rows = conn.execute("""
        SELECT job_title, company, portal, profile, pay_rate, status, applied_at
        FROM applications ORDER BY applied_at DESC LIMIT ?
    """, (limit,)).fetchall()
    conn.close()
    return [dict(r) for r in rows]
