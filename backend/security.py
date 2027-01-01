"""Server-side session authentication: password hashing, SQLite sessions & cookies.

Write endpoints reject requests that do not carry a valid ``HttpOnly`` session
cookie pointing to an instructor session in the database.
"""

import hashlib
import hmac
import os
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Cookie, Depends, HTTPException, status

from backend.database import get_db
from backend.utils import now_iso

PBKDF2_ITERATIONS = 120_000
SESSION_TTL_HOURS = 24
SESSION_COOKIE_NAME = "nti_session"
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").strip().lower() in ("1", "true", "yes")


# --------------------------------------------------------------------------- #
# Passwords
# --------------------------------------------------------------------------- #
def hash_password(password: str, salt: str | None = None) -> str:
    """Return ``pbkdf2_sha256$iterations$salt$digest`` for a plaintext password."""
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2_sha256${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored_hash: str) -> bool:
    try:
        algorithm, iterations, salt, digest = stored_hash.split("$")
        if algorithm != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)
        ).hex()
        return hmac.compare_digest(candidate, digest)
    except (ValueError, TypeError):
        return False


# --------------------------------------------------------------------------- #
# Server-side sessions
# --------------------------------------------------------------------------- #
def create_session(conn, user_id: int) -> tuple[str, str]:
    """Create a session row for ``user_id``; returns ``(session_id, expires_at)``."""
    _purge_expired_sessions(conn)
    session_id = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    expires_at = (now + timedelta(hours=SESSION_TTL_HOURS)).isoformat(timespec="seconds")
    conn.execute(
        "INSERT INTO sessions (token, user_id, created_at, expires_at) VALUES (?, ?, ?, ?)",
        (session_id, user_id, now_iso(), expires_at),
    )
    return session_id, expires_at


def delete_session(conn, session_id: str) -> None:
    conn.execute("DELETE FROM sessions WHERE token = ?", (session_id,))


def _purge_expired_sessions(conn) -> None:
    now = datetime.now(timezone.utc)
    for row in conn.execute("SELECT token, expires_at FROM sessions").fetchall():
        try:
            expired = datetime.fromisoformat(row["expires_at"]) <= now
        except ValueError:
            expired = True
        if expired:
            conn.execute("DELETE FROM sessions WHERE token = ?", (row["token"],))


# --------------------------------------------------------------------------- #
# Dependencies
# --------------------------------------------------------------------------- #
def get_current_user(
    conn=Depends(get_db),
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
) -> dict | None:
    """Return the logged-in user for a valid server-side session cookie.

    Returns ``None`` when no cookie is present. Raises 401 when a cookie is sent
    but the session is unknown or expired.
    """
    if not session_id:
        return None
    row = conn.execute(
        """
        SELECT s.expires_at,
               u.id, u.email, u.full_name, u.phone, u.role,
               st.id AS student_id
        FROM sessions s
        JOIN users u ON u.id = s.user_id
        LEFT JOIN students st ON st.user_id = u.id
        WHERE s.token = ?
        """,
        (session_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired session. Please log in again.",
        )
    try:
        expired = datetime.fromisoformat(row["expires_at"]) <= datetime.now(timezone.utc)
    except ValueError:
        expired = True
    if expired:
        delete_session(conn, session_id)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Your session has expired. Please log in again.",
        )
    return {
        "id": row["id"],
        "email": row["email"],
        "full_name": row["full_name"],
        "phone": row["phone"],
        "role": row["role"],
        "student_id": row["student_id"],
    }


def require_user(user: dict | None = Depends(get_current_user)) -> dict:
    """Any authenticated account (instructor or student)."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please log in.",
        )
    return user


def student_scope_id(user: dict | None) -> int | None:
    """Return the linked student ID when logged in as a specific student."""
    if user and user.get("role") == "student":
        return user.get("student_id")
    return None


def require_instructor(user: dict | None = Depends(get_current_user)) -> dict:
    """Only instructors may pass. Missing session -> 401, student session -> 403."""
    if user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Log in as an instructor to make changes.",
        )
    if user["role"] != "instructor":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Instructor role required for this action.",
        )
    return user
