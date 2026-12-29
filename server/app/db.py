"""SQLite storage for the shelf and generated courses."""

from __future__ import annotations

import json
import sqlite3
import threading
from pathlib import Path

_lock = threading.Lock()
_conn: sqlite3.Connection | None = None


def connect(path: Path) -> None:
    global _conn
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.executescript(
        """
        CREATE TABLE IF NOT EXISTS shelf_item (
            id TEXT PRIMARY KEY,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            text TEXT NOT NULL,
            spans_json TEXT NOT NULL,
            created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS course (
            id TEXT PRIMARY KEY,
            title TEXT NOT NULL,
            goal TEXT NOT NULL,
            depth TEXT NOT NULL,
            status TEXT NOT NULL,
            stage TEXT NOT NULL,
            message TEXT NOT NULL,
            progress INTEGER NOT NULL,
            warning TEXT NOT NULL,
            overview TEXT NOT NULL,
            sample INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS course_material (
            id TEXT PRIMARY KEY,
            course_id TEXT NOT NULL,
            name TEXT NOT NULL,
            kind TEXT NOT NULL,
            text TEXT NOT NULL,
            spans_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chapter (
            id TEXT PRIMARY KEY,
            course_id TEXT NOT NULL,
            position INTEGER NOT NULL,
            title TEXT NOT NULL,
            overview TEXT NOT NULL,
            lesson_md TEXT NOT NULL,
            summary_md TEXT NOT NULL,
            citations_json TEXT NOT NULL,
            questions_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS chapter_state (
            course_id TEXT NOT NULL,
            chapter_id TEXT NOT NULL,
            opened INTEGER NOT NULL DEFAULT 0,
            quiz_choice TEXT NOT NULL DEFAULT '',
            quiz_correct INTEGER NOT NULL DEFAULT 0,
            note TEXT NOT NULL DEFAULT '',
            PRIMARY KEY (course_id, chapter_id)
        );
        """
    )
    # Migrate existing personal databases without touching completed guides.
    columns = {row["name"] for row in conn.execute("PRAGMA table_info(course)")}
    if "guide_language" not in columns:
        conn.execute("ALTER TABLE course ADD COLUMN guide_language TEXT NOT NULL DEFAULT 'source'")
    if "quality_json" not in columns:
        conn.execute("ALTER TABLE course ADD COLUMN quality_json TEXT NOT NULL DEFAULT '{}'")
    # This edition has one worker process. No in-memory job survives a restart.
    conn.execute(
        """UPDATE course SET status = 'failed', stage = 'failed', progress = 100,
           message = 'Generation was interrupted. Retry to rebuild the guide.'
           WHERE status = 'generating'"""
    )
    conn.commit()
    _conn = conn


def _db() -> sqlite3.Connection:
    if _conn is None:
        raise RuntimeError("Database is not connected.")
    return _conn


def execute(sql: str, params: tuple = ()) -> int:
    with _lock, _db() as conn:
        return conn.execute(sql, params).rowcount


def _clear_chapters(conn: sqlite3.Connection, course_id: str) -> None:
    conn.execute("DELETE FROM chapter_state WHERE course_id = ?", (course_id,))
    conn.execute("DELETE FROM chapter WHERE course_id = ?", (course_id,))


def delete_guide(course_id: str) -> bool:
    with _lock, _db() as conn:
        _clear_chapters(conn, course_id)
        conn.execute("DELETE FROM course_material WHERE course_id = ?", (course_id,))
        return conn.execute("DELETE FROM course WHERE id = ?", (course_id,)).rowcount == 1


def commit_guide(course_id: str, rows: list[tuple], *, title: str, overview: str, quality: dict, stamp: str) -> bool:
    """Publish all validated chapters together. A deleted course must stay deleted."""
    warning = " ".join(quality["warnings"])
    stage = "partial" if warning else "ready"
    message = "Guide ready with limitations" if warning else "Your study guide is ready"
    with _lock, _db() as conn:
        updated = conn.execute(
            """UPDATE course SET title=?, overview=?, status='ready', stage=?, message=?,
               progress=100, warning=?, quality_json=?, updated_at=?
               WHERE id=? AND status='generating'""",
            (title, overview, stage, message, warning, dump_json(quality), stamp, course_id),
        )
        if not updated.rowcount:
            return False
        _clear_chapters(conn, course_id)
        conn.executemany(
            """INSERT INTO chapter
               (id, course_id, position, title, overview, lesson_md, summary_md, citations_json, questions_json)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            rows,
        )
        return True


def query_all(sql: str, params: tuple = ()) -> list[dict]:
    with _lock:
        rows = _db().execute(sql, params).fetchall()
    return [dict(row) for row in rows]


def query_one(sql: str, params: tuple = ()) -> dict | None:
    rows = query_all(sql, params)
    return rows[0] if rows else None


def dump_json(value) -> str:
    return json.dumps(value, ensure_ascii=False)


def load_json(raw: str, fallback):
    try:
        return json.loads(raw or "")
    except json.JSONDecodeError:
        return fallback
