"""Dashboard summary: attendance totals by student and by course."""

from fastapi import APIRouter, Depends, HTTPException, Query, status

from backend.database import get_db
from backend.models import SummaryOut
from backend.security import get_current_user, student_scope_id
from backend.utils import attendance_rate, stats

router = APIRouter(prefix="/api/summary", tags=["Summary"])


@router.get("", response_model=SummaryOut)
def get_summary(
    course_id: int | None = Query(default=None, gt=0, description="Scope every total to one course"),
    conn=Depends(get_db),
    user: dict | None = Depends(get_current_user),
):
    """Totals for the whole institute, or scoped to a single course.

    Attendance rate = present / (present + absent); ``null`` when nothing has
    been recorded yet. "Sessions" counts distinct course+date pairs.
    """
    if course_id is not None:
        exists = conn.execute("SELECT 1 FROM courses WHERE id = ?", (course_id,)).fetchone()
        if exists is None:
            raise HTTPException(status_code=404, detail=f"Course {course_id} not found.")

    scoped_student_id = student_scope_id(user)
    where_clauses: list[str] = []
    params: list = []
    if course_id is not None:
        where_clauses.append("course_id = ?")
        params.append(course_id)
    if scoped_student_id is not None:
        where_clauses.append("student_id = ?")
        params.append(scoped_student_id)
    where = (" WHERE " + " AND ".join(where_clauses)) if where_clauses else ""

    # ---- students in scope -------------------------------------------------
    if scoped_student_id is not None and course_id is None:
        student_rows = conn.execute(
            """
            SELECT s.id, s.student_code, u.full_name, u.email
            FROM students s
            JOIN users u ON u.id = s.user_id
            WHERE s.id = ?
            """,
            (scoped_student_id,),
        ).fetchall()
    elif scoped_student_id is not None and course_id is not None:
        student_rows = conn.execute(
            """
            SELECT s.id, s.student_code, u.full_name, u.email
            FROM students s
            JOIN users u ON u.id = s.user_id
            JOIN enrollments e ON e.student_id = s.id AND e.course_id = ?
            WHERE s.id = ?
            ORDER BY u.full_name COLLATE NOCASE, s.id
            """,
            (course_id, scoped_student_id),
        ).fetchall()
    elif course_id is None:
        student_rows = conn.execute(
            """
            SELECT s.id, s.student_code, u.full_name, u.email
            FROM students s
            JOIN users u ON u.id = s.user_id
            ORDER BY u.full_name COLLATE NOCASE, s.id
            """
        ).fetchall()
    else:
        student_rows = conn.execute(
            """
            SELECT s.id, s.student_code, u.full_name, u.email
            FROM students s
            JOIN users u ON u.id = s.user_id
            JOIN enrollments e ON e.student_id = s.id AND e.course_id = ?
            ORDER BY u.full_name COLLATE NOCASE, s.id
            """,
            (course_id,),
        ).fetchall()

    student_counts: dict[int, dict[str, int]] = {}
    for row in conn.execute(
        f"SELECT student_id, status, COUNT(*) AS n FROM attendance{where} GROUP BY student_id, status",
        params,
    ).fetchall():
        bucket = student_counts.setdefault(row["student_id"], {"present": 0, "absent": 0})
        bucket[row["status"]] = row["n"]

    students: list[dict] = []
    for row in student_rows:
        bucket = student_counts.get(row["id"], {"present": 0, "absent": 0})
        student_stats = stats(bucket["present"], bucket["absent"])
        students.append(
            {
                "student_id": row["id"],
                "student_code": row["student_code"],
                "full_name": row["full_name"],
                "email": row["email"],
                **student_stats,
            }
        )

    # ---- courses in scope --------------------------------------------------
    if scoped_student_id is not None and course_id is None:
        course_rows = conn.execute(
            """
            SELECT c.id, c.code, c.title
            FROM courses c
            JOIN enrollments e ON e.course_id = c.id AND e.student_id = ?
            ORDER BY c.code COLLATE NOCASE, c.id
            """,
            (scoped_student_id,),
        ).fetchall()
    elif scoped_student_id is not None and course_id is not None:
        course_rows = conn.execute(
            """
            SELECT c.id, c.code, c.title
            FROM courses c
            JOIN enrollments e ON e.course_id = c.id AND e.student_id = ?
            WHERE c.id = ?
            """,
            (scoped_student_id, course_id),
        ).fetchall()
    elif course_id is None:
        course_rows = conn.execute(
            "SELECT id, code, title FROM courses ORDER BY code COLLATE NOCASE, id"
        ).fetchall()
    else:
        course_rows = conn.execute(
            "SELECT id, code, title FROM courses WHERE id = ?", (course_id,)
        ).fetchall()

    enrolled_counts = {
        row["course_id"]: row["n"]
        for row in conn.execute(
            f"SELECT course_id, COUNT(*) AS n FROM enrollments{where} GROUP BY course_id", params
        ).fetchall()
    }
    course_counts: dict[int, dict[str, int]] = {}
    for row in conn.execute(
        f"""
        SELECT course_id,
               COUNT(DISTINCT date) AS sessions,
               SUM(CASE WHEN status = 'present' THEN 1 ELSE 0 END) AS present,
               SUM(CASE WHEN status = 'absent' THEN 1 ELSE 0 END) AS absent
        FROM attendance{where}
        GROUP BY course_id
        """,
        params,
    ).fetchall():
        course_counts[row["course_id"]] = {
            "sessions": row["sessions"],
            "present": row["present"] or 0,
            "absent": row["absent"] or 0,
        }

    courses: list[dict] = []
    for row in course_rows:
        bucket = course_counts.get(row["id"], {"sessions": 0, "present": 0, "absent": 0})
        course_stats = stats(bucket["present"], bucket["absent"])
        courses.append(
            {
                "course_id": row["id"],
                "code": row["code"],
                "title": row["title"],
                "enrolled_count": enrolled_counts.get(row["id"], 0),
                "sessions": bucket["sessions"],
                "present": course_stats["present"],
                "absent": course_stats["absent"],
                "total": course_stats["total"],
                "rate": course_stats["rate"],
            }
        )

    # ---- overall totals ----------------------------------------------------
    sessions = sum(course["sessions"] for course in courses)
    present = sum(course["present"] for course in courses)
    absent = sum(course["absent"] for course in courses)
    totals = {
        "students": len(students),
        "courses": len(courses),
        "enrollments": sum(enrolled_counts.values()),
        "sessions": sessions,
        "present": present,
        "absent": absent,
        "records": present + absent,
        "rate": attendance_rate(present, present + absent),
    }
    return {"course_id": course_id, "totals": totals, "students": students, "courses": courses}
