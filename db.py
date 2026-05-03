import json
import sqlite3
from datetime import datetime, timezone
from pathlib import Path
from threading import Lock

DB_PATH = Path(__file__).parent / "interview.db"
_lock = Lock()


def _conn():
    c = sqlite3.connect(DB_PATH)
    c.row_factory = sqlite3.Row
    return c


def init():
    with _lock, _conn() as c:
        c.executescript("""
        CREATE TABLE IF NOT EXISTS sessions (
            id TEXT PRIMARY KEY,
            room TEXT NOT NULL,
            candidate_name TEXT NOT NULL,
            role_context TEXT,
            technical_prompt TEXT,
            resume_json TEXT,
            language TEXT NOT NULL DEFAULT 'en',
            status TEXT NOT NULL DEFAULT 'created',
            created_at TEXT NOT NULL,
            ended_at TEXT,
            recording_url TEXT
        );
        CREATE TABLE IF NOT EXISTS evaluations (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            stage TEXT NOT NULL,
            question TEXT,
            answer TEXT,
            result_json TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(session_id) REFERENCES sessions(id)
        );
        CREATE TABLE IF NOT EXISTS summaries (
            session_id TEXT PRIMARY KEY,
            report_json TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY(session_id) REFERENCES sessions(id)
        );
        CREATE TABLE IF NOT EXISTS costs (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            session_id TEXT NOT NULL,
            turn_number INTEGER NOT NULL,
            stage TEXT,
            stt_cost REAL DEFAULT 0,
            llm_cost REAL DEFAULT 0,
            tts_cost REAL DEFAULT 0,
            eval_cost REAL DEFAULT 0,
            total_cost REAL DEFAULT 0,
            detail_json TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(session_id) REFERENCES sessions(id)
        );
        """)


def now() -> str:
    return datetime.now(timezone.utc).isoformat()


def create_session(session_id: str, room: str, name: str, role: str, prompt: str, resume: dict, language: str = "en"):
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO sessions (id, room, candidate_name, role_context, technical_prompt, resume_json, language, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, 'created', ?)",
            (session_id, room, name, role, prompt, json.dumps(resume), language, now()),
        )


def mark_session_ended(session_id: str, recording_url: str | None = None):
    with _lock, _conn() as c:
        c.execute(
            "UPDATE sessions SET status='ended', ended_at=?, recording_url=? WHERE id=?",
            (now(), recording_url, session_id),
        )


def insert_evaluation(session_id: str, stage: str, question: str, answer: str, result: dict):
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO evaluations (session_id, stage, question, answer, result_json, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (session_id, stage, question, answer, json.dumps(result), now()),
        )


def save_summary(session_id: str, report: dict):
    with _lock, _conn() as c:
        c.execute(
            "INSERT OR REPLACE INTO summaries (session_id, report_json, created_at) VALUES (?, ?, ?)",
            (session_id, json.dumps(report), now()),
        )


def get_session(session_id: str) -> dict | None:
    with _lock, _conn() as c:
        row = c.execute("SELECT * FROM sessions WHERE id=?", (session_id,)).fetchone()
        return dict(row) if row else None


def list_sessions(limit: int = 50) -> list[dict]:
    with _lock, _conn() as c:
        rows = c.execute(
            "SELECT s.*, sm.report_json FROM sessions s LEFT JOIN summaries sm ON sm.session_id=s.id ORDER BY s.created_at DESC LIMIT ?",
            (limit,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_evaluations(session_id: str) -> list[dict]:
    with _lock, _conn() as c:
        rows = c.execute(
            "SELECT * FROM evaluations WHERE session_id=? ORDER BY id",
            (session_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def insert_cost(session_id: str, turn_cost: dict):
    with _lock, _conn() as c:
        c.execute(
            "INSERT INTO costs (session_id, turn_number, stage, stt_cost, llm_cost, tts_cost, eval_cost, total_cost, detail_json, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (
                session_id,
                turn_cost.get("turn", 0),
                turn_cost.get("stage", ""),
                turn_cost.get("stt_cost", 0),
                turn_cost.get("llm_cost", 0),
                turn_cost.get("tts_cost", 0),
                turn_cost.get("eval_cost", 0),
                turn_cost.get("total", 0),
                json.dumps(turn_cost),
                now(),
            ),
        )


def get_session_costs(session_id: str) -> list[dict]:
    with _lock, _conn() as c:
        rows = c.execute(
            "SELECT * FROM costs WHERE session_id=? ORDER BY turn_number",
            (session_id,),
        ).fetchall()
        return [dict(r) for r in rows]


def get_session_total_cost(session_id: str) -> float:
    with _lock, _conn() as c:
        row = c.execute(
            "SELECT COALESCE(SUM(total_cost), 0) as total FROM costs WHERE session_id=?",
            (session_id,),
        ).fetchone()
        return row["total"] if row else 0.0
