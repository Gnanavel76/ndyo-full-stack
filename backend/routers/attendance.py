"""Attendance: course-roster marking, quick single entry, records with filters."""

import sqlite3
from datetime import date as DateType

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.database import get_db
from backend.models import (
    AttendanceCreate,
    AttendanceOut,
    AttendanceStatus,
    AttendanceUpdate,
    RosterOut,
    RosterSave,
)
from backend.security import get_current_user, require_instructor, student_scope_id
from backend.utils import now_iso

router = APIRouter(prefix="/api/attendance", tags=["Attendance"])

_RECORD_SELECT = """
    SELECT a.id, a.student_id, s.student_code, su.full_name AS student_name,
           a.course_id, c.code AS course_code, c.title AS course_title,
           a.date, a.status, u.full_name AS marked_by, a.updated_at
    FROM attendance a
    JOIN students s ON s.id = a.student_id
    JOIN users su ON su.id = s.user_id
    JOIN courses c ON c.id = a.course_id
    LEFT JOIN users u ON u.id = a.marked_by
"""


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #
def _get_course(conn, course_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM courses WHERE id = ?", (course_id,)).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Course {course_id} not found.")
    return row


def _get_student(conn, student_id: int) -> sqlite3.Row:
    row = conn.execute(
        """
        SELECT s.id, s.user_id, s.student_code, u.full_name, u.email, u.phone
        FROM students s
        JOIN users u ON u.id = s.user_id
        WHERE s.id = ?
        """,
        (student_id,),
    ).fetchone()
    if row is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Student {student_id} not found.")
    return row


def _get_record_row(conn, record_id: int) -> sqlite3.Row:
    row = conn.execute("SELECT * FROM attendance WHERE id = ?", (record_id,)).fetchone()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Attendance record {record_id} not found.",
        )
    return row


def _record_payload(conn, record_id: int) -> dict:
    row = conn.execute(_RECORD_SELECT + " WHERE a.id = ?", (record_id,)).fetchone()
    return dict(row)


def _ensure_not_future(day: DateType) -> None:
    today = DateType.today()
    if day > today:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Attendance cannot be marked for a future date ({day.isoformat()}). Today is {today.isoformat()}.",
        )


def _ensure_enrolled(conn, student: sqlite3.Row, course: sqlite3.Row) -> None:
    enrolled = conn.execute(
        "SELECT 1 FROM enrollments WHERE student_id = ? AND course_id = ?",
        (student["id"], course["id"]),
    ).fetchone()
    if enrolled is None:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{student['full_name']} is not enrolled in {course['code']}.",
        )


def _upsert(conn, student_id: int, course_id: int, day: DateType, status_value: str, user_id: int) -> tuple[int, bool]:
    """Insert or update the record for (student, course, date).

    Returns ``(record_id, created)`` where ``created`` is False when an existing
    record was updated in place.
    """
    date_text = day.isoformat()
    existing = conn.execute(
        "SELECT id FROM attendance WHERE student_id = ? AND course_id = ? AND date = ?",
        (student_id, course_id, date_text),
    ).fetchone()
    now = now_iso()
    if existing:
        conn.execute(
            "UPDATE attendance SET status = ?, marked_by = ?, updated_at = ? WHERE id = ?",
            (status_value, user_id, now, existing["id"]),
        )
        return int(existing["id"]), False
    cursor = conn.execute(
        """
        INSERT INTO attendance (student_id, course_id, date, status, marked_by, updated_at)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (student_id, course_id, date_text, status_value, user_id, now),
    )
    return int(cursor.lastrowid), True


def _roster_payload(conn, course: sqlite3.Row, day: DateType) -> dict:
    rows = conn.execute(
        """
        SELECT s.id AS student_id, s.student_code, su.full_name,
               a.status AS status, a.id AS attendance_id
        FROM enrollments e
        JOIN students s ON s.id = e.student_id
        JOIN users su ON su.id = s.user_id
        LEFT JOIN attendance a
               ON a.student_id = e.student_id
              AND a.course_id = e.course_id
              AND a.date = ?
        WHERE e.course_id = ?
        ORDER BY su.full_name COLLATE NOCASE, s.id
        """,
        (day.isoformat(), course["id"]),
    ).fetchall()
    return {
        "course_id": course["id"],
        "course_code": course["code"],
        "course_title": course["title"],
        "date": day.isoformat(),
        "records": [dict(row) for row in rows],
    }


# --------------------------------------------------------------------------- #
# Roster (course + date)
# --------------------------------------------------------------------------- #
@router.get("/roster", response_model=RosterOut)
def get_roster(
    course_id: int = Query(gt=0),
    date: DateType = Query(description="Session date, YYYY-MM-DD (today or earlier)"),
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """Enrolled students for a course on a date, with any status already recorded."""
    course = _get_course(conn, course_id)
    _ensure_not_future(date)
    payload = _roster_payload(conn, course, date)
    scoped_student_id = student_scope_id(user)
    if scoped_student_id is not None:
        payload["records"] = [
            row for row in payload["records"] if row["student_id"] == scoped_student_id
        ]
    return payload


@router.put("/roster", response_model=RosterOut)
def save_roster(
    payload: RosterSave,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Save several attendance marks for one course session in a single transaction.

    Every student must be enrolled; re-saving a date updates the same records.
    """
    course = _get_course(conn, payload.course_id)
    _ensure_not_future(payload.date)

    seen: set[int] = set()
    for item in payload.records:
        if item.student_id in seen:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Student {item.student_id} appears more than once in the roster.",
            )
        seen.add(item.student_id)
        student = _get_student(conn, item.student_id)  # 404 for unknown student IDs
        _ensure_enrolled(conn, student, course)         # 400 when not enrolled

    for item in payload.records:
        _upsert(conn, item.student_id, course["id"], payload.date, item.status, user["id"])
    return _roster_payload(conn, course, payload.date)


# --------------------------------------------------------------------------- #
# Records list + filters
# --------------------------------------------------------------------------- #
@router.get("", response_model=list[AttendanceOut])
def list_attendance(
    course_id: int | None = Query(default=None, gt=0),
    student_id: int | None = Query(default=None, gt=0),
    status_filter: AttendanceStatus | None = Query(default=None, alias="status"),
    date_from: DateType | None = Query(default=None, alias="from"),
    date_to: DateType | None = Query(default=None, alias="to"),
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """Attendance records, newest first, with optional course/student/status/date filters."""
    scoped_student_id = student_scope_id(user)
    if scoped_student_id is not None:
        if student_id is not None and student_id != scoped_student_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Students can only view their own attendance records.",
            )
        student_id = scoped_student_id
    if course_id is not None and conn.execute("SELECT 1 FROM courses WHERE id = ?", (course_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail=f"Course {course_id} not found.")
    if student_id is not None and conn.execute("SELECT 1 FROM students WHERE id = ?", (student_id,)).fetchone() is None:
        raise HTTPException(status_code=404, detail=f"Student {student_id} not found.")
    if date_from is not None and date_to is not None and date_from > date_to:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="The 'from' date must be on or before the 'to' date.",
        )

    sql = _RECORD_SELECT + " WHERE 1 = 1"
    params: list = []
    if course_id is not None:
        sql += " AND a.course_id = ?"
        params.append(course_id)
    if student_id is not None:
        sql += " AND a.student_id = ?"
        params.append(student_id)
    if status_filter is not None:
        sql += " AND a.status = ?"
        params.append(status_filter)
    if date_from is not None:
        sql += " AND a.date >= ?"
        params.append(date_from.isoformat())
    if date_to is not None:
        sql += " AND a.date <= ?"
        params.append(date_to.isoformat())
    sql += " ORDER BY a.date DESC, c.code COLLATE NOCASE, su.full_name COLLATE NOCASE"
    return [dict(row) for row in conn.execute(sql, params).fetchall()]


# --------------------------------------------------------------------------- #
# Quick single-record entry (create or update)
# --------------------------------------------------------------------------- #
@router.post("", response_model=AttendanceOut, status_code=status.HTTP_201_CREATED)
def save_attendance(
    payload: AttendanceCreate,
    response: Response,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Mark one student for one course session.

    Returns 201 when a new record is created and 200 when an existing record for
    the same (student, course, date) is updated instead.
    """
    student = _get_student(conn, payload.student_id)
    course = _get_course(conn, payload.course_id)
    _ensure_not_future(payload.date)
    _ensure_enrolled(conn, student, course)

    record_id, created = _upsert(conn, student["id"], course["id"], payload.date, payload.status, user["id"])
    if not created:
        response.status_code = status.HTTP_200_OK
    return _record_payload(conn, record_id)


@router.patch("/{record_id}", response_model=AttendanceOut)
def update_attendance(
    record_id: int,
    payload: AttendanceUpdate,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Correct the status of an existing attendance record."""
    _get_record_row(conn, record_id)
    conn.execute(
        "UPDATE attendance SET status = ?, marked_by = ?, updated_at = ? WHERE id = ?",
        (payload.status, user["id"], now_iso(), record_id),
    )
    return _record_payload(conn, record_id)


@router.delete("/{record_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_attendance(
    record_id: int,
    conn=Depends(get_db),
    user: dict = Depends(require_instructor),
):
    """Delete an attendance record."""
    _get_record_row(conn, record_id)
    conn.execute("DELETE FROM attendance WHERE id = ?", (record_id,))
    return Response(status_code=status.HTTP_204_NO_CONTENT)
