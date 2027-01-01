"""Fictional sample data for the training institute portal.

Everything here is invented: names, emails (``@student.example.edu`` /
``@ndyo.example.edu``), phone numbers (the 555-01xx range) and courses.
Session dates are generated relative to "today" so seeded attendance is always
in the past, and the attendance pattern is deterministic (fixed RNG seed).
"""

import random
from datetime import date, timedelta

from backend.database import get_db_connection
from backend.security import hash_password
from backend.utils import now_iso

DEFAULT_STUDENT_PASSWORD = "student123"
DEFAULT_INSTRUCTOR_PASSWORD = "instructor123"

INSTRUCTORS = [
    ("maya.chen@ndyo.example.edu", DEFAULT_INSTRUCTOR_PASSWORD, "Prof. Maya Chen", "+1 555 0201"),
    ("daniel.okafor@ndyo.example.edu", DEFAULT_INSTRUCTOR_PASSWORD, "Dr. Daniel Okafor", "+1 555 0202"),
    ("sofia.alvarez@ndyo.example.edu", DEFAULT_INSTRUCTOR_PASSWORD, "Prof. Sofia Alvarez", "+1 555 0203"),
]

# weekdays: Monday=0 ... Sunday=6. "sessions" is how many past sessions to seed.
COURSES = [
    {
        "id": 1,
        "code": "WEB101",
        "title": "Web Foundations: HTML, CSS & JavaScript",
        "instructor_name": "Prof. Maya Chen",
        "schedule": "Mon & Wed · 10:00-11:30",
        "weekdays": (0, 2),
        "sessions": 8,
        "roster": [1, 2, 3],
    },
    {
        "id": 2,
        "code": "PY201",
        "title": "Python Programming",
        "instructor_name": "Dr. Daniel Okafor",
        "schedule": "Tue & Thu · 09:00-10:30",
        "weekdays": (1, 3),
        "sessions": 8,
        "roster": [1, 2, 3],
    },
    {
        "id": 3,
        "code": "DB210",
        "title": "Relational Databases & SQL",
        "instructor_name": "Prof. Sofia Alvarez",
        "schedule": "Mon & Wed · 13:00-14:30",
        "weekdays": (0, 2),
        "sessions": 6,
        "roster": [1, 2, 3],
    },
]

STUDENTS = [
    (1, "Aisha Patel", "aisha.patel@student.example.edu", "+1 555 0101"),
    (2, "Liam O'Connor", "liam.oconnor@student.example.edu", "+1 555 0102"),
    (3, "Mei Lin", "mei.lin@student.example.edu", "+1 555 0103"),
]

# Probability that a given student attends a given session (drives varied rates).
ATTENDANCE_PROPENSITY = {
    1: 0.96,
    2: 0.90,
    3: 0.86,
}

RNG_SEED = 20260101


def _past_session_dates(today: date, weekdays: tuple[int, ...], count: int) -> list[date]:
    """Return the most recent ``count`` class dates before ``today``, oldest first."""
    weeks_back = count // len(weekdays) + 2
    dates: set[date] = set()
    for weekday in weekdays:
        delta = (today.weekday() - weekday) % 7
        if delta == 0:
            delta = 7  # never schedule a session on "today"
        latest = today - timedelta(days=delta)
        for week in range(weeks_back):
            dates.add(latest - timedelta(weeks=week))
    ordered = sorted(d for d in dates if d < today)
    return ordered[-count:]


def seed_database(conn, today: date | None = None) -> dict:
    """Insert users (instructors + students), courses, enrollments and attendance."""
    today = today or date.today()
    rng = random.Random(RNG_SEED)
    created_at = now_iso()

    instructor_user_ids: dict[str, int] = {}
    for email, password, full_name, phone in INSTRUCTORS:
        cursor = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, phone, role, created_at)
            VALUES (?, ?, ?, ?, 'instructor', ?)
            """,
            (email, hash_password(password), full_name, phone, created_at),
        )
        instructor_user_ids[full_name] = int(cursor.lastrowid)
    default_instructor_id = instructor_user_ids["Prof. Maya Chen"]

    for course in COURSES:
        instructor_id = instructor_user_ids.get(course["instructor_name"], default_instructor_id)
        conn.execute(
            """
            INSERT INTO courses (id, code, title, instructor_id, schedule, created_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                course["id"],
                course["code"],
                course["title"],
                instructor_id,
                course["schedule"],
                created_at,
            ),
        )

    student_pw_hash = hash_password(DEFAULT_STUDENT_PASSWORD)
    for sid, full_name, email, phone in STUDENTS:
        joined = (today - timedelta(days=75 - sid)).isoformat() + "T09:00:00+00:00"
        user_cursor = conn.execute(
            """
            INSERT INTO users (email, password_hash, full_name, phone, role, created_at)
            VALUES (?, ?, ?, ?, 'student', ?)
            """,
            (email, student_pw_hash, full_name, phone, joined),
        )
        user_id = int(user_cursor.lastrowid)
        conn.execute(
            """
            INSERT INTO students (id, user_id, student_code, created_at)
            VALUES (?, ?, ?, ?)
            """,
            (sid, user_id, f"STU-{sid:04d}", joined),
        )

    enrollments = 0
    attendance_records = 0
    enrolled_at = (today - timedelta(days=45)).isoformat() + "T09:00:00+00:00"

    for course in COURSES:
        marker_id = instructor_user_ids.get(course["instructor_name"], default_instructor_id)
        for sid in course["roster"]:
            conn.execute(
                "INSERT INTO enrollments (student_id, course_id, enrolled_at) VALUES (?, ?, ?)",
                (sid, course["id"], enrolled_at),
            )
            enrollments += 1

        # Seed all past sessions for every enrolled student in the course.
        for session_date in _past_session_dates(today, course["weekdays"], course["sessions"]):
            for sid in course["roster"]:
                is_present = rng.random() < ATTENDANCE_PROPENSITY[sid]
                conn.execute(
                    """
                    INSERT INTO attendance (student_id, course_id, date, status, marked_by, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        sid,
                        course["id"],
                        session_date.isoformat(),
                        "present" if is_present else "absent",
                        marker_id,
                        session_date.isoformat() + "T12:00:00+00:00",
                    ),
                )
                attendance_records += 1

    return {
        "users": len(INSTRUCTORS) + len(STUDENTS),
        "courses": len(COURSES),
        "students": len(STUDENTS),
        "enrollments": enrollments,
        "attendance": attendance_records,
    }


def seed_if_empty() -> dict | None:
    """Seed a fresh database once. Returns inserted counts, or None if already seeded."""
    conn = get_db_connection()
    try:
        existing = conn.execute("SELECT COUNT(*) AS n FROM users").fetchone()["n"]
        if existing:
            return None
        counts = seed_database(conn)
        conn.commit()
        return counts
    finally:
        conn.close()
