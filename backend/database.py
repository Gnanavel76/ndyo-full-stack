"""SQLite connection handling and schema for the training institute portal.

The database is a single SQLite file (``backend/db/app.db`` by default).
Tests point ``DB_PATH`` at a temporary file so they never touch real data.
"""

import os
import sqlite3
from pathlib import Path

DB_DIR = Path(__file__).resolve().parent / "db"
DB_PATH = Path(os.getenv("DATABASE_PATH", str(DB_DIR / "app.db")))

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    email         TEXT NOT NULL COLLATE NOCASE UNIQUE,
    password_hash TEXT NOT NULL,
    full_name     TEXT NOT NULL,
    phone         TEXT,
    role          TEXT NOT NULL CHECK (role IN ('instructor', 'student')),
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    token      TEXT PRIMARY KEY,
    user_id    INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    created_at TEXT NOT NULL,
    expires_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS students (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    user_id      INTEGER NOT NULL UNIQUE REFERENCES users(id) ON DELETE CASCADE,
    student_code TEXT NOT NULL COLLATE NOCASE UNIQUE,
    created_at   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS courses (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    code          TEXT NOT NULL COLLATE NOCASE UNIQUE,
    title         TEXT NOT NULL,
    instructor_id INTEGER NOT NULL REFERENCES users(id) ON DELETE RESTRICT,
    schedule      TEXT NOT NULL DEFAULT '',
    created_at    TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS enrollments (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id  INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    course_id   INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    enrolled_at TEXT NOT NULL,
    UNIQUE (student_id, course_id)
);

CREATE TABLE IF NOT EXISTS attendance (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    student_id INTEGER NOT NULL REFERENCES students(id) ON DELETE CASCADE,
    course_id  INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
    date       TEXT NOT NULL,
    status     TEXT NOT NULL CHECK (status IN ('present', 'absent')),
    marked_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at TEXT NOT NULL,
    UNIQUE (student_id, course_id, date)
);

CREATE INDEX IF NOT EXISTS idx_attendance_course_date ON attendance (course_id, date);
CREATE INDEX IF NOT EXISTS idx_attendance_student ON attendance (student_id);
CREATE INDEX IF NOT EXISTS idx_enrollments_course ON enrollments (course_id);
CREATE INDEX IF NOT EXISTS idx_courses_instructor ON courses (instructor_id);
"""


def get_db_connection() -> sqlite3.Connection:
    """Open a new connection with row access by name and foreign keys enforced.

    ``check_same_thread=False`` is required because FastAPI runs synchronous
    dependencies and endpoints in a threadpool: the request-scoped connection
    can be opened, used and closed on different worker threads. Each request
    still gets its own connection, so no connection is shared between requests.
    The busy timeout lets concurrent writers wait briefly instead of failing.
    """
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, timeout=10.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def begin_immediate(conn: sqlite3.Connection) -> None:
    """Start a write transaction now, taking SQLite's write lock up front.

    Use this before a read-compute-write sequence that must be atomic across
    concurrent requests (for example generating the next student code). SQLite
    allows one writer at a time; other writers wait up to the busy timeout.
    """
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")


def get_db():
    """FastAPI dependency: one connection per request.

    Commits when the request succeeds, rolls back on any exception (including
    HTTPException), and always closes the connection.
    """
    conn = get_db_connection()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create every table/index if missing and drop the old Task demo table."""
    conn = get_db_connection()
    try:
        # WAL lets the frontend's parallel reads run while a write is in flight.
        conn.execute("PRAGMA journal_mode = WAL")
        # The starter project shipped a "tasks" demo table; it is no longer used.
        conn.execute("DROP TABLE IF EXISTS tasks")
        conn.executescript(SCHEMA)
        conn.commit()
    finally:
        conn.close()
