"""Small shared helpers used across routers and the seed module."""

from datetime import datetime, timezone


def now_iso() -> str:
    """Current UTC time as an ISO-8601 string with an explicit offset."""
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def like_pattern(term: str) -> str:
    """Turn a user search term into a safe SQL LIKE pattern (use with ESCAPE '\\')."""
    escaped = term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


def attendance_rate(present: int, total: int) -> float | None:
    """Present / total as a 0..1 float, or None when nothing has been recorded yet."""
    if total <= 0:
        return None
    return round(present / total, 4)


def stats(present: int, absent: int) -> dict:
    """Build the shared attendance-stats block."""
    total = present + absent
    return {
        "present": present,
        "absent": absent,
        "total": total,
        "rate": attendance_rate(present, total),
    }
