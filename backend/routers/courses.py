"""Course catalogue: list/search, detail with roster, create, update, delete."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.database import get_db
from backend.models import CourseCreate, CourseDetailOut, CourseOut, CourseUpdate
from backend.security import get_current_user, require_instructor, student_scope_id
from backend.utils import like_pattern, now_iso, stats

router = APIRouter(prefix="/api/courses", tags=["Courses"])


_COURSE_SELECT = """
    SELECT c.id, c.code, c.title, c.instructor_id,
           u.full_name AS instructor_name, c.schedule, c.created_at
    FROM courses c
    JOIN users u ON u.id = c.instructor_id
"""


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _get_course_row(conn, course_id: int) -> sqlite3.Row:
    row = conn.execute(_COURSE_SELECT + " WHERE c.id = ?", (course_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Course {course_id} not found.",
        )
    return row


def _ensure_instructor_exists(conn, instructor_id: int) -> None:
    row = conn.execute(
        "SELECT role FROM users WHERE id = ?", (instructor_id,)
    ).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Instructor {instructor_id} not found.",
        )
    if row["role"] != "instructor":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"User {instructor_id} is not an instructor.",
        )


def _enrolled_counts(conn, course_ids: list[int]) -> dict[int, int]:
    if not course_ids:
        return {}
    placeholders = ",".join("?" for _ in course_ids)
    rows = conn.execute(
        f"SELECT course_id, COUNT(*) AS n FROM enrollments WHERE course_id IN ({placeholders}) GROUP BY course_id",
        course_ids,
    ).fetchall()
    return {row["course_id"]: row["n"] for row in rows}


def _attendance_by_course(conn, course_ids: list[int]) -> dict[int, dict]:
    """Return ``{course_id: {"sessions", "present", "absent"}}``."""
    if not course_ids:
        return {}
    placeholders = ",".join("?" for _ in course_ids)
    rows = conn.execute(
        f"""
        SELECT course_id,
               COUNT(DISTINCT date) AS sessions,
               SUM(CASE WHEN status = 'present' THEN 1 ELSE 0 END) AS present,
               SUM(CASE WHEN status = 'absent' THEN 1 ELSE 0 END) AS absent
        FROM attendance
        WHERE course_id IN ({placeholders})
        GROUP BY course_id
        """,
        course_ids,
    ).fetchall()
    result: dict[int, dict] = {}
    for row in rows:
        result[row["course_id"]] = {
            "sessions": row["sessions"],
            "present": row["present"] or 0,
            "absent": row["absent"] or 0,
        }
    return result


def _build_courses(conn, rows: list[sqlite3.Row]) -> list[dict]:
    course_ids = [row["id"] for row in rows]
    enrolled = _enrolled_counts(conn, course_ids)
    attendance = _attendance_by_course(conn, course_ids)
    result: list[dict] = []
    for row in rows:
        bucket = attendance.get(row["id"], {"sessions": 0, "present": 0, "absent": 0})
        result.append(
            {
                **dict(row),
                "enrolled_count": enrolled.get(row["id"], 0),
                "attendance": {
                    **stats(bucket["present"], bucket["absent"]),
                    "sessions": bucket["sessions"],
                },
            }
        )
    return result


def _course_detail(conn, row: sqlite3.Row) -> dict:
    """CourseOut plus the enrolled roster with per-student totals in this course."""
    base = _build_courses(conn, [row])[0]
    roster_rows = conn.execute(
        """
        SELECT s.id AS student_id, s.student_code, u.full_name, u.email, e.enrolled_at
        FROM enrollments e
        JOIN students s ON s.id = e.student_id
        JOIN users u ON u.id = s.user_id
        WHERE e.course_id = ?
        ORDER BY u.full_name COLLATE NOCASE, s.id
        """,
        (row["id"],),
    ).fetchall()
    count_rows = conn.execute(
        "SELECT student_id, status, COUNT(*) AS n FROM attendance WHERE course_id = ? GROUP BY student_id, status",
        (row["id"],),
    ).fetchall()
    counts: dict[int, dict[str, int]] = {}
    for count_row in count_rows:
        bucket = counts.setdefault(count_row["student_id"], {"present": 0, "absent": 0})
        bucket[count_row["status"]] = count_row["n"]

    roster: list[dict] = []
    for student in roster_rows:
        bucket = counts.get(student["student_id"], {"present": 0, "absent": 0})
        roster.append({**dict(student), "attendance": stats(bucket["present"], bucket["absent"])})
    return {**base, "roster": roster}


def _ensure_unique_code(conn, code: str, exclude_id: int | None = None) -> None:
    if exclude_id is None:
        duplicate = conn.execute("SELECT id FROM courses WHERE code = ?", (code,)).fetchone()
    else:
        duplicate = conn.execute(
            "SELECT id FROM courses WHERE code = ? AND id != ?", (code, exclude_id)
        ).fetchone()
    if duplicate:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f'Course code "{code}" already exists.',
        )


# --------------------------------------------------------------------------- #
# Endpoints
# --------------------------------------------------------------------------- #
@router.get("", response_model=list[CourseOut])
def list_courses(
    q: str | None = Query(default=None, max_length=100, description="Search code, title or instructor"),
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """List courses with enrollment counts and attendance totals.

    When logged in as a specific student, only courses they are enrolled in are returned.
    """
    sql = _COURSE_SELECT + " WHERE 1 = 1"
    params: list = []
    scoped_student_id = student_scope_id(user)
    if scoped_student_id is not None:
        sql += " AND c.id IN (SELECT course_id FROM enrollments WHERE student_id = ?)"
        params.append(scoped_student_id)
    if q and q.strip():
        pattern = like_pattern(q.strip())
        sql += (
            " AND (c.code LIKE ? ESCAPE '\\' OR c.title LIKE ? ESCAPE '\\'"
            " OR u.full_name LIKE ? ESCAPE '\\')"
        )
        params.extend([pattern, pattern, pattern])
    sql += " ORDER BY c.code COLLATE NOCASE, c.id"
    rows = conn.execute(sql, params).fetchall()
    return _build_courses(conn, rows)


@router.post("", response_model=CourseDetailOut, status_code=status.HTTP_201_CREATED)
def create_course(
    payload: CourseCreate,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Add a course. Codes are normalised to upper case and must be unique."""
    _ensure_unique_code(conn, payload.code)
    _ensure_instructor_exists(conn, payload.instructor_id)
    try:
        cursor = conn.execute(
            """
            INSERT INTO courses (code, title, instructor_id, schedule, created_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            (payload.code, payload.title, payload.instructor_id, payload.schedule, now_iso()),
        )
    except sqlite3.IntegrityError:
        # Safety net for two simultaneous requests claiming the same code.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f'Course code "{payload.code}" already exists.',
        )
    return _course_detail(conn, _get_course_row(conn, int(cursor.lastrowid)))


@router.get("/{course_id}", response_model=CourseDetailOut)
def get_course(
    course_id: int,
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """Course detail with enrolled roster and attendance totals per student."""
    course_row = _get_course_row(conn, course_id)
    scoped_student_id = student_scope_id(user)
    if scoped_student_id is not None:
        enrolled = conn.execute(
            "SELECT 1 FROM enrollments WHERE student_id = ? AND course_id = ?",
            (scoped_student_id, course_id),
        ).fetchone()
        if enrolled is None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students can only view courses they are enrolled in.",
            )
    detail = _course_detail(conn, course_row)
    if scoped_student_id is not None:
        detail["roster"] = [
            row for row in detail["roster"] if row["student_id"] == scoped_student_id
        ]
    return detail


@router.put("/{course_id}", response_model=CourseDetailOut)
def update_course(
    course_id: int,
    payload: CourseUpdate,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Edit a course's code, title, instructor or schedule."""
    _get_course_row(conn, course_id)
    _ensure_unique_code(conn, payload.code, exclude_id=course_id)
    _ensure_instructor_exists(conn, payload.instructor_id)
    conn.execute(
        "UPDATE courses SET code = ?, title = ?, instructor_id = ?, schedule = ? WHERE id = ?",
        (payload.code, payload.title, payload.instructor_id, payload.schedule, course_id),
    )
    return _course_detail(conn, _get_course_row(conn, course_id))


@router.delete("/{course_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_course(
    course_id: int,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Delete a course only when nobody is enrolled in it."""
    row = _get_course_row(conn, course_id)
    enrolled = conn.execute(
        "SELECT COUNT(*) AS n FROM enrollments WHERE course_id = ?", (course_id,)
    ).fetchone()["n"]
    if enrolled:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=(
                f"Cannot delete {row['code']}: {enrolled} student(s) are still enrolled. "
                "Remove the enrollments first."
            ),
        )
    conn.execute("DELETE FROM courses WHERE id = ?", (course_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
