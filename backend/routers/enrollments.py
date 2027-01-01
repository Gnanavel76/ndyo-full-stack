"""Enrollments: list/filter, enroll a student in a course, remove an enrollment."""

import sqlite3

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.database import get_db
from backend.models import EnrollmentCreate, EnrollmentOut
from backend.security import get_current_user, require_instructor, student_scope_id
from backend.utils import now_iso

router = APIRouter(prefix="/api/enrollments", tags=["Enrollments"])

_BASE_SELECT = """
    SELECT e.id, e.student_id, s.student_code, su.full_name AS student_name,
           e.course_id, c.code AS course_code, c.title AS course_title, e.enrolled_at
    FROM enrollments e
    JOIN students s ON s.id = e.student_id
    JOIN users su ON su.id = s.user_id
    JOIN courses c ON c.id = e.course_id
"""


def _get_enrollment_row(conn, enrollment_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM enrollments WHERE id = ?", (enrollment_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Enrollment {enrollment_id} not found.",
        )
    return row


@router.get("", response_model=list[EnrollmentOut])
def list_enrollments(
    course_id: int | None = Query(default=None, gt=0),
    student_id: int | None = Query(default=None, gt=0),
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """List enrollments, optionally filtered by course and/or student."""
    scoped_student_id = student_scope_id(user)
    if scoped_student_id is not None:
        if student_id is not None and student_id != scoped_student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students can only view their own enrollments.",
            )
        student_id = scoped_student_id
    if course_id is not None:
        if conn.execute("SELECT 1 FROM courses WHERE id = ?", (course_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail=f"Course {course_id} not found.")
    if student_id is not None:
        if conn.execute("SELECT 1 FROM students WHERE id = ?", (student_id,)).fetchone() is None:
            raise HTTPException(status_code=404, detail=f"Student {student_id} not found.")

    sql = _BASE_SELECT + " WHERE 1 = 1"
    params: list = []
    if course_id is not None:
        sql += " AND e.course_id = ?"
        params.append(course_id)
    if student_id is not None:
        sql += " AND e.student_id = ?"
        params.append(student_id)
    sql += " ORDER BY c.code COLLATE NOCASE, su.full_name COLLATE NOCASE"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


@router.post("", response_model=EnrollmentOut, status_code=status.HTTP_201_CREATED)
def create_enrollment(
    payload: EnrollmentCreate,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Enroll a student in a course. Both IDs must exist and the pair must be new."""
    student = conn.execute(
        "SELECT id FROM students WHERE id = ?", (payload.student_id,)
    ).fetchone()
    if student is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Student {payload.student_id} not found.",
        )
    course = conn.execute("SELECT id FROM courses WHERE id = ?", (payload.course_id,)).fetchone()
    if course is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Course {payload.course_id} not found.",
        )
    existing = conn.execute(
        "SELECT id FROM enrollments WHERE student_id = ? AND course_id = ?",
        (payload.student_id, payload.course_id),
    ).fetchone()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already enrolled in this course.",
        )

    try:
        cursor = conn.execute(
            "INSERT INTO enrollments (student_id, course_id, enrolled_at) VALUES (?, ?, ?)",
            (payload.student_id, payload.course_id, now_iso()),
        )
    except sqlite3.IntegrityError:
        # Safety net for two simultaneous requests enrolling the same pair.
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Student is already enrolled in this course.",
        )
    row = conn.execute(_BASE_SELECT + " WHERE e.id = ?", (int(cursor.lastrowid),)).fetchone()
    return dict(row)


@router.delete("/{enrollment_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_enrollment(
    enrollment_id: int,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Remove an enrollment while preserving any attendance recorded for that student+course."""
    _get_enrollment_row(conn, enrollment_id)
    conn.execute("DELETE FROM enrollments WHERE id = ?", (enrollment_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
