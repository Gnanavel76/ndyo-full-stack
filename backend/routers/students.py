"""Student records: list/search/filter, create, update and delete."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.database import begin_immediate, get_db
from backend.models import StudentCreate, StudentOut, StudentUpdate
from backend.security import get_current_user, hash_password, require_instructor, student_scope_id
from backend.seed import DEFAULT_STUDENT_PASSWORD
from backend.utils import like_pattern, now_iso, stats

router = APIRouter(prefix="/api/students", tags=["Students"])

_STUDENT_SELECT = """
    SELECT s.id, s.user_id, s.student_code, u.full_name, u.email, u.phone, s.created_at
    FROM students s
    JOIN users u ON u.id = s.user_id
"""


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _get_student_row(conn, student_id: int) -> sqlite3.Row:
    row = conn.execute(_STUDENT_SELECT + " WHERE s.id = ?", (student_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student {student_id} not found.",
        )
    return row


def _enrollments_for(conn, student_ids: list[int]) -> dict[int, list[dict]]:
    if not student_ids:
        return {}
    placeholders = ",".join("?" for _ in student_ids)
    rows = conn.execute(
        f"""
        SELECT e.id AS enrollment_id, e.student_id, e.course_id, e.enrolled_at,
               c.code, c.title, c.instructor_id, u.full_name AS instructor_name, c.schedule
        FROM enrollments e
        JOIN courses c ON c.id = e.course_id
        JOIN users u ON u.id = c.instructor_id
        WHERE e.student_id IN ({placeholders})
        ORDER BY c.code COLLATE NOCASE
        """,
        student_ids,
    ).fetchall()
    grouped: dict[int, list[dict]] = {}
    for row in rows:
        grouped.setdefault(row["student_id"], []).append(dict(row))
    return grouped


def _attendance_counts(conn, student_ids: list[int]) -> dict[tuple[int, int], dict[str, int]]:
    """Return ``{(student_id, course_id): {"present": n, "absent": n}}``."""
    if not student_ids:
        return {}
    placeholders = ",".join("?" for _ in student_ids)
    rows = conn.execute(
        f"""
        SELECT student_id, course_id, status, COUNT(*) AS n
        FROM attendance
        WHERE student_id IN ({placeholders})
        GROUP BY student_id, course_id, status
        """,
        student_ids,
    ).fetchall()
    counts: dict[tuple[int, int], dict[str, int]] = {}
    for row in rows:
        bucket = counts.setdefault(
            (row["student_id"], row["course_id"]), {"present": 0, "absent": 0}
        )
        bucket[row["status"]] = row["n"]
    return counts


def _build_students(
    conn, rows: list[sqlite3.Row], course_id: int | None = None
) -> list[dict]:
    """Assemble StudentOut payloads.

    When ``course_id`` is supplied, each student's ``enrollments`` and
    ``attendance`` are scoped to that course (used by the course filter).
    """
    student_ids = [row["id"] for row in rows]
    enrollments = _enrollments_for(conn, student_ids)
    counts = _attendance_counts(conn, student_ids)

    result: list[dict] = []
    for row in rows:
        sid = row["id"]
        present = 0
        absent = 0
        enrollment_items: list[dict] = []
        for item in enrollments.get(sid, []):
            if course_id is not None and item["course_id"] != course_id:
                continue
            bucket = counts.get((sid, item["course_id"]), {"present": 0, "absent": 0})
            present += bucket["present"]
            absent += bucket["absent"]
            enrollment_items.append(
                {**item, "attendance": stats(bucket["present"], bucket["absent"])}
            )
        result.append(
            {
                **dict(row),
                "enrollments": enrollment_items,
                "attendance": stats(present, absent),
            }
        )
    return result


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@router.get("", response_model=list[StudentOut])
def list_students(
    q: str | None = Query(default=None, max_length=100, description="Search name, code or email"),
    course_id: int | None = Query(default=None, gt=0, description="Only students enrolled in this course"),
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """List students with their enrollments and attendance totals.

    When logged in as a specific student, only that student's record is returned.
    """
    if course_id is not None:
        course = conn.execute("SELECT id FROM courses WHERE id = ?", (course_id,)).fetchone()
        if course is None:
            raise HTTPException(status_code=404, detail=f"Course {course_id} not found.")

    sql = _STUDENT_SELECT + " WHERE 1 = 1"
    params: list = []
    scoped_student_id = student_scope_id(user)
    if scoped_student_id is not None:
        sql += " AND s.id = ?"
        params.append(scoped_student_id)
    if q and q.strip():
        pattern = like_pattern(q.strip())
        sql += (
            " AND (u.full_name LIKE ? ESCAPE '\\' OR s.student_code LIKE ? ESCAPE '\\'"
            " OR u.email LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])
    if course_id is not None:
        sql += " AND s.id IN (SELECT student_id FROM enrollments WHERE course_id = ?)"
        params.append(course_id)
    sql += " ORDER BY u.full_name COLLATE NOCASE, s.id"

    rows = conn.execute(sql, params).fetchall()
    return _build_students(conn, rows, course_id)


@router.post("", response_model=StudentOut, status_code=status.HTTP_201_CREATED)
def create_student(
    payload: StudentCreate,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Add a student. A student code (STU-0001, ...) is generated automatically."""
    # Lock the database for writing before reading MAX(id)/sqlite_sequence, so
    # two simultaneous "Add student" requests can never pick the same code.
    begin_immediate(conn)
    duplicate = conn.execute(
        "SELECT id FROM users WHERE email = ?", (payload.email,)
    ).fetchone()
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f'A user with email "{payload.email}" already exists.',
        )

    # Take the higher of MAX(id)+1 and AUTOINCREMENT's sequence so codes of
    # deleted students are never reused.
    seq_row = conn.execute(
        "SELECT seq FROM sqlite_sequence WHERE name = 'students'"
    ).fetchone()
    next_id = max(
        conn.execute("SELECT COALESCE(MAX(id), 0) + 1 AS n FROM students").fetchone()["n"],
        (seq_row["seq"] if seq_row else 0) + 1,
    )
    created_at = now_iso()
    user_cursor = conn.execute(
        """
        INSERT INTO users (email, password_hash, full_name, phone, role, created_at)
        VALUES (?, ?, ?, ?, 'student', ?)
        """,
        (
            payload.email,
            hash_password(DEFAULT_STUDENT_PASSWORD),
            payload.full_name,
            payload.phone,
            created_at,
        ),
    )
    user_id = int(user_cursor.lastrowid)
    conn.execute(
        """
        INSERT INTO students (id, user_id, student_code, created_at)
        VALUES (?, ?, ?, ?)
        """,
        (next_id, user_id, f"STU-{next_id:04d}", created_at),
    )
    return _build_students(conn, [_get_student_row(conn, next_id)])[0]


@router.get("/{student_id}", response_model=StudentOut)
def get_student(
    student_id: int,
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """Student detail with every enrollment and per-course attendance totals."""
    scoped_student_id = student_scope_id(user)
    if scoped_student_id is not None and student_id != scoped_student_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Students can only view their own record.",
        )
    row = _get_student_row(conn, student_id)
    return _build_students(conn, [row])[0]


@router.put("/{student_id}", response_model=StudentOut)
def update_student(
    student_id: int,
    payload: StudentUpdate,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Edit a student's name, email or phone."""
    row = _get_student_row(conn, student_id)
    duplicate = conn.execute(
        "SELECT id FROM users WHERE email = ? AND id != ?", (payload.email, row["user_id"])
    ).fetchone()
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f'A user with email "{payload.email}" already exists.',
        )
    conn.execute(
        "UPDATE users SET full_name = ?, email = ?, phone = ? WHERE id = ?",
        (payload.full_name, payload.email, payload.phone, row["user_id"]),
    )
    return _build_students(conn, [_get_student_row(conn, student_id)])[0]


@router.delete("/{student_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_student(
    student_id: int,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Delete a student who has no attendance history (enrollments cascade)."""
    row = _get_student_row(conn, student_id)
    record_count = conn.execute(
        "SELECT COUNT(*) AS n FROM attendance WHERE student_id = ?", (student_id,)
    ).fetchone()["n"]
    if record_count:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot delete {row['full_name']}: {record_count} attendance record(s) "
                "exist for this student. Delete those records first."
            ),
        )
    conn.execute("DELETE FROM users WHERE id = ?", (row["user_id"],))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
