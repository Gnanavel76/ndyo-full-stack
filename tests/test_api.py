"""API tests for the training institute records & attendance portal.

Every test gets a brand-new, seeded SQLite database in a temporary folder, so
the real ``backend/db/app.db`` is never touched.
"""

from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

import backend.database as database
from backend.main import app
from backend.seed import seed_if_empty

TODAY = date.today().isoformat()
YESTERDAY = (date.today() - timedelta(days=1)).isoformat()
TOMORROW = (date.today() + timedelta(days=1)).isoformat()
OLD_SESSION = "2024-01-01"  # a Monday long before any seeded session
OTHER_OLD_SESSION = "2024-01-08"

INSTRUCTOR = {"email": "maya.chen@ndyo.example.edu", "password": "instructor123"}
STUDENT = {"email": "aisha.patel@student.example.edu", "password": "student123"}


# --------------------------------------------------------------------------- #
# Fixtures
# --------------------------------------------------------------------------- #
@pytest.fixture()
def client(tmp_path, monkeypatch):
    """Fresh seeded database + test client for each test."""
    monkeypatch.setattr(database, "DB_PATH", tmp_path / "test.db")
    database.init_db()
    assert seed_if_empty() is not None
    return TestClient(app)


def login(client, credentials) -> dict:
    res = client.post("/api/auth/login", json=credentials)
    assert res.status_code == 200, res.text
    assert "token" not in res.json()
    session_id = res.cookies.get("nti_session")
    assert session_id, "Expected HttpOnly session cookie nti_session"
    return {"Cookie": f"nti_session={session_id}"}


@pytest.fixture()
def instructor(client):
    return login(client, INSTRUCTOR)


@pytest.fixture()
def student(client):
    return login(client, STUDENT)


def new_student(client, instructor, name="Ada Lovelace", email="ada.lovelace@student.example.edu"):
    res = client.post("/api/students", json={"full_name": name, "email": email}, headers=instructor)
    assert res.status_code == 201, res.text
    return res.json()


def enroll(client, instructor, student_id, course_id):
    res = client.post(
        "/api/enrollments",
        json={"student_id": student_id, "course_id": course_id},
        headers=instructor,
    )
    assert res.status_code == 201, res.text
    return res.json()


# --------------------------------------------------------------------------- #
# Auth, roles and token handling
# --------------------------------------------------------------------------- #
def test_login_instructor_and_me(client):
    res = client.post("/api/auth/login", json=INSTRUCTOR)
    assert res.status_code == 200
    body = res.json()
    assert "token" not in body
    session_id = res.cookies.get("nti_session")
    assert session_id
    set_cookie = res.headers.get("set-cookie", "").lower()
    assert "httponly" in set_cookie
    assert "samesite=lax" in set_cookie
    assert body["user"]["role"] == "instructor"
    assert body["user"]["email"] == INSTRUCTOR["email"]
    assert body["user"]["full_name"] == "Prof. Maya Chen"

    me = client.get("/api/auth/me", headers={"Cookie": f"nti_session={session_id}"})
    assert me.status_code == 200
    assert me.json() == body["user"]


def test_login_invalid_credentials(client):
    assert client.post("/api/auth/login", json={"email": INSTRUCTOR["email"], "password": "wrong"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "nobody@ndyo.example.edu", "password": "x"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "", "password": ""}).status_code == 422


def test_schema_uses_email_user_profile_and_instructor_id(client):
    conn = database.get_db_connection()
    try:
        user_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)").fetchall()}
        assert "username" not in user_cols
        assert {"id", "email", "password_hash", "full_name", "phone", "role", "created_at"} <= user_cols

        student_cols = {row["name"] for row in conn.execute("PRAGMA table_info(students)").fetchall()}
        assert "user_id" in student_cols
        assert "full_name" not in student_cols
        assert "phone" not in student_cols
        assert "email" not in student_cols

        course_cols = {row["name"] for row in conn.execute("PRAGMA table_info(courses)").fetchall()}
        assert "instructor_id" in course_cols
        assert "instructor_name" not in course_cols

        course_fks = [dict(row) for row in conn.execute("PRAGMA foreign_key_list(courses)").fetchall()]
        assert any(fk["from"] == "instructor_id" and fk["table"] == "users" and fk["to"] == "id" for fk in course_fks)
    finally:
        conn.close()


def test_login_options_and_selected_instructor_student_scoping(client):
    options_res = client.get("/api/auth/options")
    assert options_res.status_code == 200
    options = options_res.json()
    instructor_names = [item["full_name"] for item in options["instructors"]]
    assert "Prof. Maya Chen" in instructor_names
    assert "Dr. Daniel Okafor" in instructor_names
    assert len(options["students"]) >= 3

    # Log in as a specific instructor selected by email
    inst_res = client.post(
        "/api/auth/login",
        json={"email": "daniel.okafor@ndyo.example.edu", "password": "instructor123"},
    )
    assert inst_res.status_code == 200
    inst_body = inst_res.json()
    assert inst_body["user"]["full_name"] == "Dr. Daniel Okafor"
    assert inst_body["user"]["role"] == "instructor"
    inst_headers = {"Cookie": f"nti_session={inst_res.cookies.get('nti_session')}"}
    me_inst = client.get("/api/auth/me", headers=inst_headers)
    assert me_inst.status_code == 200
    assert me_inst.json()["full_name"] == "Dr. Daniel Okafor"

    # Log in as a specific student selected by email
    selected = options["students"][0]
    other = options["students"][1]
    stu_res = client.post(
        "/api/auth/login",
        json={"email": selected["email"], "password": "student123"},
    )
    assert stu_res.status_code == 200
    stu_body = stu_res.json()
    assert stu_body["user"]["full_name"] == selected["full_name"]
    assert stu_body["user"]["student_id"] == selected["id"]
    stu_headers = {"Cookie": f"nti_session={stu_res.cookies.get('nti_session')}"}

    # /api/auth/me preserves the selected student identity
    me_stu = client.get("/api/auth/me", headers=stu_headers)
    assert me_stu.status_code == 200
    assert me_stu.json()["student_id"] == selected["id"]
    assert me_stu.json()["full_name"] == selected["full_name"]

    # Every read endpoint returns only the logged-in student's record
    students = client.get("/api/students", headers=stu_headers).json()
    assert [s["id"] for s in students] == [selected["id"]]
    assert client.get(f"/api/students/{selected['id']}", headers=stu_headers).status_code == 200
    assert client.get(f"/api/students/{other['id']}", headers=stu_headers).status_code == 403

    attendance = client.get("/api/attendance", headers=stu_headers).json()
    assert all(row["student_id"] == selected["id"] for row in attendance)
    assert client.get(f"/api/attendance?student_id={other['id']}", headers=stu_headers).status_code == 403

    enrollments = client.get("/api/enrollments", headers=stu_headers).json()
    assert all(row["student_id"] == selected["id"] for row in enrollments)

    summary = client.get("/api/summary", headers=stu_headers).json()
    assert [s["student_id"] for s in summary["students"]] == [selected["id"]]
    assert summary["totals"]["students"] == 1

    roster = client.get(f"/api/attendance/roster?course_id=1&date={TODAY}", headers=stu_headers).json()
    assert all(row["student_id"] == selected["id"] for row in roster["records"])

    course_detail = client.get("/api/courses/1", headers=stu_headers).json()
    assert all(row["student_id"] == selected["id"] for row in course_detail["roster"])


def test_student_role_can_read_everything_but_edit_nothing(client, student):
    # Reads are allowed for the student (viewer) role.
    for url in ["/api/students", "/api/students/1", "/api/courses", "/api/courses/1",
                "/api/enrollments", "/api/summary", "/api/attendance"]:
        assert client.get(url, headers=student).status_code == 200, url

    # Every write is rejected with 403.
    writes = [
        ("post", "/api/students", {"full_name": "New Person", "email": "new.person@student.example.edu"}),
        ("put", "/api/students/1", {"full_name": "Changed Name", "email": "aisha.patel@student.example.edu"}),
        ("delete", "/api/students/1", None),
        ("post", "/api/courses", {"code": "CS150", "title": "Intro to CS", "instructor_id": 1}),
        ("put", "/api/courses/1", {"code": "WEB101", "title": "Hacked", "instructor_id": 1}),
        ("delete", "/api/courses/1", None),
        ("post", "/api/enrollments", {"student_id": 1, "course_id": 5}),
        ("delete", "/api/enrollments/1", None),
        ("post", "/api/attendance", {"student_id": 1, "course_id": 1, "date": YESTERDAY, "status": "present"}),
        ("put", "/api/attendance/roster", {"course_id": 5, "date": YESTERDAY, "records": [{"student_id": 2, "status": "present"}]}),
        ("patch", "/api/attendance/1", {"status": "absent"}),
        ("delete", "/api/attendance/1", None),
    ]
    for method, url, payload in writes:
        kwargs = {"headers": student}
        if payload is not None:
            kwargs["json"] = payload
        res = getattr(client, method)(url, **kwargs)
        assert res.status_code == 403, f"{method.upper()} {url} -> {res.status_code} {res.text}"
        assert res.json()["detail"] == "Instructor role required for this action."


def test_write_endpoints_require_valid_token(client):
    # No Authorization header at all -> 401.
    assert client.post("/api/students", json={"full_name": "No Token", "email": "no.token@student.example.edu"}).status_code == 401
    assert client.post("/api/courses", json={"code": "CS150", "title": "Intro to CS", "instructor_id": 1}).status_code == 401
    assert client.post("/api/enrollments", json={"student_id": 1, "course_id": 5}).status_code == 401
    assert client.post("/api/attendance", json={"student_id": 1, "course_id": 1, "date": YESTERDAY, "status": "present"}).status_code == 401
    assert client.put("/api/attendance/roster", json={"course_id": 5, "date": YESTERDAY, "records": [{"student_id": 2, "status": "present"}]}).status_code == 401
    assert client.patch("/api/attendance/1", json={"status": "absent"}).status_code == 401
    assert client.delete("/api/attendance/1").status_code == 401
    assert client.delete("/api/students/1").status_code == 401
    assert client.put("/api/students/1", json={"full_name": "X Y", "email": "x.y@student.example.edu"}).status_code == 401
    assert client.delete("/api/courses/1").status_code == 401
    assert client.delete("/api/enrollments/1").status_code == 401
    assert client.post("/api/auth/logout").status_code == 401

    # Unknown session cookie -> 401.
    client.cookies.clear()
    assert client.get("/api/auth/me", headers={"Cookie": "nti_session=not-a-real-session"}).status_code == 401
    assert client.post(
        "/api/students",
        json={"full_name": "Bad Session", "email": "bad.session@student.example.edu"},
        headers={"Cookie": "nti_session=not-a-real-session"},
    ).status_code == 401


def test_logout_invalidates_token(client):
    headers = login(client, INSTRUCTOR)
    assert client.get("/api/auth/me", headers=headers).status_code == 200

    res = client.post("/api/auth/logout", headers=headers)
    assert res.status_code == 200
    client.cookies.clear()

    assert client.get("/api/auth/me", headers=headers).status_code == 401
    assert client.post("/api/auth/logout", headers=headers).status_code == 401
    assert client.post(
        "/api/students",
        json={"full_name": "After Logout", "email": "after.logout@student.example.edu"},
        headers=headers,
    ).status_code == 401


def test_expired_session_is_rejected(client):
    headers = login(client, INSTRUCTOR)
    session_id = headers["Cookie"].split("=", 1)[1]
    conn = database.get_db_connection()
    conn.execute("UPDATE sessions SET expires_at = ? WHERE token = ?", ("2020-01-01T00:00:00+00:00", session_id))
    conn.commit()
    conn.close()

    res = client.get("/api/auth/me", headers=headers)
    assert res.status_code == 401
    assert "expired" in res.json()["detail"].lower()


def test_student_login_returns_student_role(client):
    headers = login(client, STUDENT)
    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200
    assert me.json()["role"] == "student"
    assert me.json()["email"] == STUDENT["email"]
    assert me.json()["full_name"] == "Aisha Patel"


# --------------------------------------------------------------------------- #
# Seeded sample data
# --------------------------------------------------------------------------- #
def test_sample_data_is_loaded(client):
    summary = client.get("/api/summary").json()
    assert summary["totals"] == {
        "students": 12,
        "courses": 5,
        "enrollments": 29,
        "sessions": 32,
        "present": 145,
        "absent": 47,
        "records": 192,
        "rate": round(145 / 192, 4),
    }

    students = client.get("/api/students").json()
    assert len(students) == 12
    assert [s["id"] for s in students] != sorted(s["id"] for s in students)  # sorted by name, not id
    assert all(s["student_code"] == f"STU-{s['id']:04d}" for s in students)
    assert all(s["email"].endswith("@student.example.edu") for s in students)

    courses = client.get("/api/courses").json()
    assert [c["code"] for c in courses] == ["DB210", "DSA301", "PY201", "UX110", "WEB101"]
    assert sum(c["enrolled_count"] for c in courses) == 29

    # Every seeded attendance record is in the past (none today or later).
    records = client.get("/api/attendance").json()
    assert len(records) == 192
    assert all(r["date"] < TODAY for r in records)
    assert all(r["status"] in ("present", "absent") for r in records)


def test_seed_is_idempotent(client):
    assert seed_if_empty() is None
    assert len(client.get("/api/students").json()) == 12
    assert client.get("/api/summary").json()["totals"]["records"] == 192


# --------------------------------------------------------------------------- #
# Filters on students and courses
# --------------------------------------------------------------------------- #
def test_student_search_and_course_filter(client):
    by_name = client.get("/api/students", params={"q": "aisha"}).json()
    assert [s["full_name"] for s in by_name] == ["Aisha Patel"]

    by_code = client.get("/api/students", params={"q": "stu-0003"}).json()
    assert [s["full_name"] for s in by_code] == ["Mei Lin"]

    by_email = client.get("/api/students", params={"q": "OCONNOR@"}).json()
    assert [s["full_name"] for s in by_email] == ["Liam O'Connor"]

    assert client.get("/api/students", params={"q": "zzzz-no-match"}).json() == []
    # LIKE wildcards in the search term are treated literally.
    assert client.get("/api/students", params={"q": "%"}).json() == []
    assert client.get("/api/students", params={"q": "_"}).json() == []

    # Course filter: UX110 (id 5) has 4 enrolled students, results scoped to it.
    ux = client.get("/api/students", params={"course_id": 5}).json()
    assert len(ux) == 4
    assert all(len(s["enrollments"]) == 1 and s["enrollments"][0]["course_id"] == 5 for s in ux)
    # Combined search + course filter.
    assert client.get("/api/students", params={"course_id": 5, "q": "zara"}).json() == []
    assert len(client.get("/api/students", params={"course_id": 5, "q": "liam"}).json()) == 1

    assert client.get("/api/students", params={"course_id": 999}).status_code == 404
    assert client.get("/api/students", params={"course_id": "abc"}).status_code == 422


def test_course_search_and_detail(client):
    assert [c["code"] for c in client.get("/api/courses", params={"q": "python"}).json()] == ["PY201"]
    assert [c["code"] for c in client.get("/api/courses", params={"q": "okafor"}).json()] == ["DSA301", "PY201"]
    assert client.get("/api/courses", params={"q": "nothing-here"}).json() == []

    detail = client.get("/api/courses/1").json()
    assert detail["code"] == "WEB101"
    assert detail["enrolled_count"] == 7
    assert len(detail["roster"]) == 7
    roster_present = sum(r["attendance"]["present"] for r in detail["roster"])
    roster_absent = sum(r["attendance"]["absent"] for r in detail["roster"])
    assert roster_present == detail["attendance"]["present"]
    assert roster_absent == detail["attendance"]["absent"]
    assert detail["attendance"]["sessions"] == 8

    assert client.get("/api/courses/999").status_code == 404
    assert client.get("/api/courses/abc").status_code == 422
    assert client.get("/api/students/999").status_code == 404


# --------------------------------------------------------------------------- #
# Students CRUD + validation
# --------------------------------------------------------------------------- #
def test_create_student_and_input_validation(client, instructor):
    res = client.post(
        "/api/students",
        json={"full_name": "  Ada   Lovelace ", "email": "  Ada.Lovelace@Student.Example.edu ", "phone": "+1 555 0199"},
        headers=instructor,
    )
    assert res.status_code == 201
    body = res.json()
    assert body["full_name"] == "Ada Lovelace"
    assert body["email"] == "ada.lovelace@student.example.edu"
    assert body["student_code"] == "STU-0013"
    assert body["phone"] == "+1 555 0199"
    assert body["enrollments"] == []
    assert body["attendance"] == {"present": 0, "absent": 0, "total": 0, "rate": None}

    # Duplicate email (case-insensitive) -> 409.
    dup = client.post(
        "/api/students",
        json={"full_name": "Ada Clone", "email": "ADA.LOVELACE@student.example.edu"},
        headers=instructor,
    )
    assert dup.status_code == 409
    assert "already exists" in dup.json()["detail"]

    invalid_payloads = [
        {"full_name": "A", "email": "a@student.example.edu"},                    # name too short
        {"full_name": "123 456", "email": "numbers@student.example.edu"},        # no letters
        {"full_name": "Valid Name", "email": "not-an-email"},                    # bad email
        {"full_name": "Valid Name", "email": "missing-domain@example"},          # bad email
        {"full_name": "Valid Name", "email": "valid@student.example.edu", "phone": "call-me"},
        {"full_name": "Valid Name", "email": "valid@student.example.edu", "phone": "12"},
        {"full_name": "Valid Name"},                                             # email missing
    ]
    for payload in invalid_payloads:
        res = client.post("/api/students", json=payload, headers=instructor)
        assert res.status_code == 422, f"{payload} -> {res.status_code}"

    # Nothing invalid was stored.
    assert len(client.get("/api/students").json()) == 13


def test_update_student(client, instructor):
    res = client.put(
        "/api/students/1",
        json={"full_name": "Aisha R. Patel", "email": "aisha.patel@student.example.edu", "phone": ""},
        headers=instructor,
    )
    assert res.status_code == 200
    assert res.json()["full_name"] == "Aisha R. Patel"
    assert res.json()["phone"] is None
    assert res.json()["student_code"] == "STU-0001"  # code is stable
    assert res.json()["attendance"]["total"] == 22  # history untouched

    # Email that belongs to another student -> 409.
    conflict = client.put(
        "/api/students/1",
        json={"full_name": "Aisha Patel", "email": "mei.lin@student.example.edu"},
        headers=instructor,
    )
    assert conflict.status_code == 409

    assert client.put("/api/students/999", json={"full_name": "No One", "email": "no.one@student.example.edu"}, headers=instructor).status_code == 404
    assert client.put("/api/students/1", json={"full_name": "", "email": "bad"}, headers=instructor).status_code == 422


def test_delete_student_rules(client, instructor):
    # Student 1 has attendance history -> deletion is blocked.
    blocked = client.delete("/api/students/1", headers=instructor)
    assert blocked.status_code == 409
    assert "attendance record" in blocked.json()["detail"]

    # A brand-new student with no attendance can be deleted, enrollments cascade.
    created = new_student(client, instructor)
    enroll(client, instructor, created["id"], 1)
    assert client.delete(f"/api/students/{created['id']}", headers=instructor).status_code == 204
    assert client.get(f"/api/students/{created['id']}").status_code == 404
    assert client.get("/api/enrollments", params={"student_id": created["id"]}).status_code == 404

    # Once a student has attendance, they are protected.
    created2 = new_student(client, instructor, name="Grace Hopper", email="grace.hopper@student.example.edu")
    enroll(client, instructor, created2["id"], 1)
    marked = client.post(
        "/api/attendance",
        json={"student_id": created2["id"], "course_id": 1, "date": YESTERDAY, "status": "present"},
        headers=instructor,
    )
    assert marked.status_code == 201
    assert client.delete(f"/api/students/{created2['id']}", headers=instructor).status_code == 409

    assert client.delete("/api/students/999", headers=instructor).status_code == 404


def test_student_codes_are_not_reused_after_delete(client, instructor):
    first = new_student(client, instructor)
    assert first["student_code"] == "STU-0013"
    assert client.delete(f"/api/students/{first['id']}", headers=instructor).status_code == 204
    second = new_student(client, instructor, name="Alan Turing", email="alan.turing@student.example.edu")
    assert second["student_code"] == "STU-0014"
    assert second["id"] == 14


# --------------------------------------------------------------------------- #
# Course CRUD
# --------------------------------------------------------------------------- #
def test_course_crud_and_validation(client, instructor):
    options = client.get("/api/auth/options").json()
    by_name = {item["full_name"]: item["id"] for item in options["instructors"]}
    maya_id = by_name["Prof. Maya Chen"]
    daniel_id = by_name["Dr. Daniel Okafor"]
    student_user_id = client.get("/api/auth/me", headers=login(client, STUDENT)).json()["id"]

    res = client.post(
        "/api/courses",
        json={"code": "cs-150", "title": "  Intro to   Computer Science ", "instructor_id": maya_id, "schedule": "Fri · 09:00-10:00"},
        headers=instructor,
    )
    assert res.status_code == 201
    course = res.json()
    assert course["code"] == "CS150"  # case, spaces and dashes are normalised away
    assert course["title"] == "Intro to Computer Science"
    assert course["instructor_id"] == maya_id
    assert course["instructor_name"] == "Prof. Maya Chen"
    assert course["enrolled_count"] == 0
    assert course["roster"] == []
    assert course["attendance"] == {"present": 0, "absent": 0, "total": 0, "rate": None, "sessions": 0}
    course_id = course["id"]

    # Invalid instructor_id (unknown or not an instructor) -> 404 / 400.
    assert client.post(
        "/api/courses",
        json={"code": "CS151", "title": "Missing Instructor", "instructor_id": 9999},
        headers=instructor,
    ).status_code == 404
    assert client.post(
        "/api/courses",
        json={"code": "CS152", "title": "Student Instructor", "instructor_id": student_user_id},
        headers=instructor,
    ).status_code == 400

    # Duplicate code, regardless of case/dash/space formatting -> 409.
    for code in ["CS-150", "cs150", "cs 150", "CS150"]:
        dup = client.post(
            "/api/courses",
            json={"code": code, "title": "Duplicate", "instructor_id": maya_id},
            headers=instructor,
        )
        assert dup.status_code == 409, code

    for code in ["C1", "ABCDEFG123", "CS", "CS10101", "12345"]:
        bad = client.post(
            "/api/courses",
            json={"code": code, "title": "Bad Code", "instructor_id": maya_id},
            headers=instructor,
        )
        assert bad.status_code == 422, code

    assert client.post(
        "/api/courses",
        json={"code": "CS160", "title": "x", "instructor_id": maya_id},
        headers=instructor,
    ).status_code == 422
    assert client.post(
        "/api/courses",
        json={"code": "CS160", "title": "Valid Title", "instructor_id": daniel_id},
        headers=instructor,
    ).status_code == 201

    # Update (re-saving with the same code is allowed).
    upd = client.put(
        f"/api/courses/{course_id}",
        json={"code": "cs150", "title": "Intro to Computer Science II", "instructor_id": daniel_id, "schedule": ""},
        headers=instructor,
    )
    assert upd.status_code == 200
    assert upd.json()["code"] == "CS150"
    assert upd.json()["title"] == "Intro to Computer Science II"
    assert upd.json()["instructor_id"] == daniel_id
    assert upd.json()["instructor_name"] == "Dr. Daniel Okafor"

    # Renaming onto an existing code -> 409.
    clash = client.put(
        f"/api/courses/{course_id}",
        json={"code": "PY201", "title": "Clash", "instructor_id": daniel_id},
        headers=instructor,
    )
    assert clash.status_code == 409

    assert client.put("/api/courses/999", json={"code": "CS999", "title": "Missing", "instructor_id": maya_id}, headers=instructor).status_code == 404

    # Delete an empty course works; unknown -> 404; seeded course with enrollments -> 409.
    assert client.delete(f"/api/courses/{course_id}", headers=instructor).status_code == 204
    assert client.get(f"/api/courses/{course_id}").status_code == 404
    assert client.delete(f"/api/courses/{course_id}", headers=instructor).status_code == 404

    blocked = client.delete("/api/courses/1", headers=instructor)
    assert blocked.status_code == 409
    assert "WEB101" in blocked.json()["detail"]
    assert client.get("/api/courses/1").status_code == 200


def test_delete_course_allowed_after_enrollments_removed(client, instructor):
    options = client.get("/api/auth/options").json()
    sofia_id = next(item["id"] for item in options["instructors"] if item["full_name"] == "Prof. Sofia Alvarez")
    course = client.post(
        "/api/courses",
        json={"code": "CS200", "title": "Discrete Math", "instructor_id": sofia_id},
        headers=instructor,
    ).json()
    student = new_student(client, instructor)
    enr = enroll(client, instructor, student["id"], course["id"])

    assert client.delete(f"/api/courses/{course['id']}", headers=instructor).status_code == 409
    assert client.delete(f"/api/enrollments/{enr['id']}", headers=instructor).status_code == 204
    assert client.delete(f"/api/courses/{course['id']}", headers=instructor).status_code == 204


# --------------------------------------------------------------------------- #
# Enrollments
# --------------------------------------------------------------------------- #
def test_enrollment_create_duplicate_invalid_and_remove(client, instructor):
    student = new_student(client, instructor)

    res = client.post("/api/enrollments", json={"student_id": student["id"], "course_id": 2}, headers=instructor)
    assert res.status_code == 201
    enrollment = res.json()
    assert enrollment["student_id"] == student["id"]
    assert enrollment["student_code"] == "STU-0013"
    assert enrollment["course_code"] == "PY201"
    assert enrollment["course_title"] == "Python Programming"

    # Duplicate -> 409.
    assert client.post("/api/enrollments", json={"student_id": student["id"], "course_id": 2}, headers=instructor).status_code == 409
    # Invalid IDs -> 404 with a clear message.
    missing_student = client.post("/api/enrollments", json={"student_id": 9999, "course_id": 2}, headers=instructor)
    assert missing_student.status_code == 404
    assert missing_student.json()["detail"] == "Student 9999 not found."
    missing_course = client.post("/api/enrollments", json={"student_id": student["id"], "course_id": 9999}, headers=instructor)
    assert missing_course.status_code == 404
    assert missing_course.json()["detail"] == "Course 9999 not found."
    assert client.post("/api/enrollments", json={"student_id": 0, "course_id": 2}, headers=instructor).status_code == 422

    # Filters.
    mine = client.get("/api/enrollments", params={"student_id": student["id"]}).json()
    assert [e["course_code"] for e in mine] == ["PY201"]
    py201 = client.get("/api/enrollments", params={"course_id": 2}).json()
    assert len(py201) == 7
    assert len(client.get("/api/enrollments", params={"student_id": 1, "course_id": 2}).json()) == 1
    assert client.get("/api/enrollments", params={"student_id": 1, "course_id": 5}).json() == []
    assert client.get("/api/enrollments", params={"course_id": 999}).status_code == 404
    assert client.get("/api/enrollments", params={"student_id": 999}).status_code == 404

    # Student detail reflects the enrollment with zero attendance.
    detail = client.get(f"/api/students/{student['id']}").json()
    assert [e["code"] for e in detail["enrollments"]] == ["PY201"]
    assert detail["enrollments"][0]["attendance"] == {"present": 0, "absent": 0, "total": 0, "rate": None}

    # Remove enrollment; second removal -> 404.
    assert client.delete(f"/api/enrollments/{enrollment['id']}", headers=instructor).status_code == 204
    assert client.delete(f"/api/enrollments/{enrollment['id']}", headers=instructor).status_code == 404
    assert client.get("/api/enrollments", params={"student_id": student["id"]}).json() == []


def test_unenrolling_removes_attendance_for_that_course_only(client, instructor):
    before = client.get("/api/students/1").json()
    web = next(e for e in before["enrollments"] if e["code"] == "WEB101")
    other_total = before["attendance"]["total"] - web["attendance"]["total"]
    assert web["attendance"]["total"] > 0
    assert other_total > 0

    res = client.delete(f"/api/enrollments/{web['enrollment_id']}", headers=instructor)
    assert res.status_code == 204

    after = client.get("/api/students/1").json()
    assert all(e["code"] != "WEB101" for e in after["enrollments"])
    assert after["attendance"]["total"] == other_total  # only WEB101 history disappeared
    records = client.get("/api/attendance", params={"student_id": 1, "course_id": 1}).json()
    assert records == []

    # Re-enrolling starts with a clean slate for that course.
    enroll(client, instructor, 1, 1)
    again = client.get("/api/students/1").json()
    web_again = next(e for e in again["enrollments"] if e["code"] == "WEB101")
    assert web_again["attendance"] == {"present": 0, "absent": 0, "total": 0, "rate": None}


# --------------------------------------------------------------------------- #
# Attendance: quick entry, updates and totals
# --------------------------------------------------------------------------- #
def test_quick_mark_create_then_update_and_totals(client, instructor):
    student = new_student(client, instructor)
    enroll(client, instructor, student["id"], 1)
    sid = student["id"]

    before_summary = client.get("/api/summary").json()["totals"]

    # Create -> 201.
    first = client.post(
        "/api/attendance",
        json={"student_id": sid, "course_id": 1, "date": YESTERDAY, "status": "present"},
        headers=instructor,
    )
    assert first.status_code == 201
    record = first.json()
    assert record["status"] == "present"
    assert record["student_name"] == "Ada Lovelace"
    assert record["course_code"] == "WEB101"
    assert record["date"] == YESTERDAY
    assert record["marked_by"] == "Prof. Maya Chen"
    record_id = record["id"]

    student_after = client.get(f"/api/students/{sid}").json()
    assert student_after["attendance"] == {"present": 1, "absent": 0, "total": 1, "rate": 1.0}
    assert student_after["enrollments"][0]["attendance"] == {"present": 1, "absent": 0, "total": 1, "rate": 1.0}

    summary = client.get("/api/summary").json()["totals"]
    assert summary["records"] == before_summary["records"] + 1
    assert summary["present"] == before_summary["present"] + 1
    assert summary["absent"] == before_summary["absent"]

    # Update the same (student, course, date) -> 200, same record ID, no duplicate.
    second = client.post(
        "/api/attendance",
        json={"student_id": sid, "course_id": 1, "date": YESTERDAY, "status": "absent"},
        headers=instructor,
    )
    assert second.status_code == 200
    assert second.json()["id"] == record_id
    assert second.json()["status"] == "absent"
    assert len(client.get("/api/attendance", params={"student_id": sid}).json()) == 1

    student_final = client.get(f"/api/students/{sid}").json()
    assert student_final["attendance"] == {"present": 0, "absent": 1, "total": 1, "rate": 0.0}

    summary2 = client.get("/api/summary").json()["totals"]
    assert summary2["records"] == before_summary["records"] + 1  # still one new record
    assert summary2["present"] == before_summary["present"]
    assert summary2["absent"] == before_summary["absent"] + 1

    # Course detail agrees.
    web = client.get("/api/courses/1").json()
    roster_row = next(r for r in web["roster"] if r["student_id"] == sid)
    assert roster_row["attendance"] == {"present": 0, "absent": 1, "total": 1, "rate": 0.0}


def test_quick_mark_accepts_today(client, instructor):
    student = new_student(client, instructor)
    enroll(client, instructor, student["id"], 5)
    res = client.post(
        "/api/attendance",
        json={"student_id": student["id"], "course_id": 5, "date": TODAY, "status": "present"},
        headers=instructor,
    )
    assert res.status_code == 201
    assert res.json()["date"] == TODAY


def test_quick_mark_invalid_ids_and_rules(client, instructor):
    # Unknown student / course -> 404.
    res = client.post("/api/attendance", json={"student_id": 9999, "course_id": 1, "date": YESTERDAY, "status": "present"}, headers=instructor)
    assert res.status_code == 404
    assert res.json()["detail"] == "Student 9999 not found."
    res = client.post("/api/attendance", json={"student_id": 1, "course_id": 9999, "date": YESTERDAY, "status": "present"}, headers=instructor)
    assert res.status_code == 404
    assert res.json()["detail"] == "Course 9999 not found."

    # Student exists but is not enrolled in that course -> 400.
    res = client.post("/api/attendance", json={"student_id": 1, "course_id": 5, "date": YESTERDAY, "status": "present"}, headers=instructor)
    assert res.status_code == 400
    assert "not enrolled" in res.json()["detail"]

    # Future date -> 400.
    res = client.post("/api/attendance", json={"student_id": 1, "course_id": 1, "date": TOMORROW, "status": "present"}, headers=instructor)
    assert res.status_code == 400
    assert "future" in res.json()["detail"]

    # Bad status / bad date format / missing fields -> 422.
    for payload in [
        {"student_id": 1, "course_id": 1, "date": YESTERDAY, "status": "late"},
        {"student_id": 1, "course_id": 1, "date": "01-02-2026", "status": "present"},
        {"student_id": 1, "course_id": 1, "date": "2026-13-45", "status": "present"},
        {"student_id": 1, "course_id": 1, "date": YESTERDAY},
        {"student_id": -1, "course_id": 1, "date": YESTERDAY, "status": "present"},
    ]:
        assert client.post("/api/attendance", json=payload, headers=instructor).status_code == 422, payload

    # None of the rejected requests created a record.
    assert client.get("/api/attendance", params={"from": TODAY}).json() == []


# --------------------------------------------------------------------------- #
# Attendance: roster marking
# --------------------------------------------------------------------------- #
def test_roster_read_and_save_flow(client, instructor):
    # UX110 (id 5) has 4 enrolled students.
    empty = client.get("/api/attendance/roster", params={"course_id": 5, "date": OLD_SESSION})
    assert empty.status_code == 200
    body = empty.json()
    assert body["course_code"] == "UX110"
    assert body["date"] == OLD_SESSION
    assert len(body["records"]) == 4
    assert all(r["status"] is None and r["attendance_id"] is None for r in body["records"])
    ids = [r["student_id"] for r in body["records"]]

    before = client.get("/api/summary", params={"course_id": 5}).json()["totals"]

    # Mark 2 present, 1 absent.
    save = client.put(
        "/api/attendance/roster",
        json={
            "course_id": 5,
            "date": OLD_SESSION,
            "records": [
                {"student_id": ids[0], "status": "present"},
                {"student_id": ids[1], "status": "present"},
                {"student_id": ids[2], "status": "absent"},
            ],
        },
        headers=instructor,
    )
    assert save.status_code == 200
    saved = save.json()
    assert [r["status"] for r in saved["records"]] == ["present", "present", "absent", None]
    assert all(r["attendance_id"] is not None for r in saved["records"][:3])
    assert saved["records"][3]["attendance_id"] is None

    after = client.get("/api/summary", params={"course_id": 5}).json()["totals"]
    assert after["records"] == before["records"] + 3
    assert after["present"] == before["present"] + 2
    assert after["absent"] == before["absent"] + 1
    assert after["sessions"] == before["sessions"] + 1

    # Re-saving the same date updates in place (no duplicates), and can add the 4th student.
    resave = client.put(
        "/api/attendance/roster",
        json={
            "course_id": 5,
            "date": OLD_SESSION,
            "records": [
                {"student_id": ids[0], "status": "absent"},
                {"student_id": ids[1], "status": "present"},
                {"student_id": ids[2], "status": "absent"},
                {"student_id": ids[3], "status": "present"},
            ],
        },
        headers=instructor,
    )
    assert resave.status_code == 200
    records = resave.json()["records"]
    assert [r["status"] for r in records] == ["absent", "present", "absent", "present"]
    assert [r["attendance_id"] for r in records[:3]] == [r["attendance_id"] for r in saved["records"][:3]]

    after2 = client.get("/api/summary", params={"course_id": 5}).json()["totals"]
    assert after2["records"] == before["records"] + 4
    assert after2["present"] == before["present"] + 2
    assert after2["absent"] == before["absent"] + 2
    assert after2["sessions"] == before["sessions"] + 1

    # The records list shows exactly 4 rows for that date.
    listed = client.get("/api/attendance", params={"course_id": 5, "from": OLD_SESSION, "to": OLD_SESSION}).json()
    assert len(listed) == 4
    assert {r["status"] for r in listed} == {"present", "absent"}
    assert all(r["marked_by"] == "Prof. Maya Chen" for r in listed)


def test_roster_existing_session_is_prefilled(client, instructor):
    # The seeded WEB101 sessions should come back with statuses already set.
    latest = client.get("/api/attendance", params={"course_id": 1}).json()[0]["date"]
    roster = client.get("/api/attendance/roster", params={"course_id": 1, "date": latest}).json()
    assert roster["date"] == latest
    assert len(roster["records"]) == 7
    assert all(r["status"] in ("present", "absent") for r in roster["records"])
    assert all(r["attendance_id"] is not None for r in roster["records"])


def test_roster_validation_is_atomic(client, instructor):
    before = client.get("/api/summary", params={"course_id": 5}).json()["totals"]

    # One valid student + one not enrolled in UX110 -> 400 and nothing saved.
    res = client.put(
        "/api/attendance/roster",
        json={
            "course_id": 5,
            "date": OTHER_OLD_SESSION,
            "records": [
                {"student_id": 2, "status": "present"},   # enrolled in UX110
                {"student_id": 1, "status": "present"},   # NOT enrolled in UX110
            ],
        },
        headers=instructor,
    )
    assert res.status_code == 400
    assert "not enrolled" in res.json()["detail"]
    assert client.get("/api/summary", params={"course_id": 5}).json()["totals"] == before
    assert client.get("/api/attendance", params={"from": OTHER_OLD_SESSION, "to": OTHER_OLD_SESSION}).json() == []

    # Unknown student ID -> 404, nothing saved.
    res = client.put(
        "/api/attendance/roster",
        json={"course_id": 5, "date": OTHER_OLD_SESSION, "records": [{"student_id": 9999, "status": "present"}]},
        headers=instructor,
    )
    assert res.status_code == 404
    assert res.json()["detail"] == "Student 9999 not found."

    # Unknown course -> 404.
    res = client.put(
        "/api/attendance/roster",
        json={"course_id": 9999, "date": OLD_SESSION, "records": [{"student_id": 2, "status": "present"}]},
        headers=instructor,
    )
    assert res.status_code == 404
    assert res.json()["detail"] == "Course 9999 not found."

    # Duplicate student in the same payload -> 400.
    res = client.put(
        "/api/attendance/roster",
        json={
            "course_id": 5,
            "date": OTHER_OLD_SESSION,
            "records": [{"student_id": 2, "status": "present"}, {"student_id": 2, "status": "absent"}],
        },
        headers=instructor,
    )
    assert res.status_code == 400
    assert "more than once" in res.json()["detail"]

    # Future date -> 400 (save and read).
    res = client.put(
        "/api/attendance/roster",
        json={"course_id": 5, "date": TOMORROW, "records": [{"student_id": 2, "status": "present"}]},
        headers=instructor,
    )
    assert res.status_code == 400
    assert "future" in res.json()["detail"]
    assert client.get("/api/attendance/roster", params={"course_id": 5, "date": TOMORROW}).status_code == 400

    # Bad payloads -> 422.
    assert client.put("/api/attendance/roster", json={"course_id": 5, "date": OLD_SESSION, "records": []}, headers=instructor).status_code == 422
    assert client.put("/api/attendance/roster", json={"course_id": 5, "date": OLD_SESSION, "records": [{"student_id": 2, "status": "late"}]}, headers=instructor).status_code == 422
    assert client.put("/api/attendance/roster", json={"course_id": 5, "date": "yesterday", "records": [{"student_id": 2, "status": "present"}]}, headers=instructor).status_code == 422
    assert client.get("/api/attendance/roster", params={"course_id": 5, "date": TOMORROW}).status_code == 400
    assert client.get("/api/attendance/roster", params={"course_id": 999, "date": OLD_SESSION}).status_code == 404
    assert client.get("/api/attendance/roster", params={"course_id": 5}).status_code == 422

    # Still untouched.
    assert client.get("/api/summary", params={"course_id": 5}).json()["totals"] == before


# --------------------------------------------------------------------------- #
# Attendance: record filters, PATCH and DELETE
# --------------------------------------------------------------------------- #
def test_attendance_record_filters(client):
    absent = client.get("/api/attendance", params={"course_id": 1, "status": "absent"}).json()
    assert len(absent) > 0
    assert all(r["course_id"] == 1 and r["status"] == "absent" for r in absent)

    mine = client.get("/api/attendance", params={"student_id": 1, "course_id": 1}).json()
    assert len(mine) == 8
    assert all(r["student_id"] == 1 and r["course_id"] == 1 for r in mine)
    assert [r["date"] for r in mine] == sorted((r["date"] for r in mine), reverse=True)

    latest = mine[0]["date"]
    one_day = client.get("/api/attendance", params={"course_id": 1, "from": latest, "to": latest}).json()
    assert len(one_day) == 7
    assert all(r["date"] == latest for r in one_day)

    # Combined filters, including an empty-but-valid combination.
    assert client.get("/api/attendance", params={"student_id": 1, "course_id": 5}).json() == []
    assert client.get("/api/attendance", params={"course_id": 5, "status": "present", "student_id": 2}).json() != []

    # Invalid filter values.
    assert client.get("/api/attendance", params={"from": TOMORROW, "to": YESTERDAY}).status_code == 400
    assert client.get("/api/attendance", params={"status": "late"}).status_code == 422
    assert client.get("/api/attendance", params={"from": "not-a-date"}).status_code == 422
    assert client.get("/api/attendance", params={"course_id": 999}).status_code == 404
    assert client.get("/api/attendance", params={"student_id": 999}).status_code == 404
    assert client.get("/api/attendance", params={"course_id": 0}).status_code == 422


def test_patch_and_delete_attendance_record(client, instructor):
    record = client.get("/api/attendance", params={"student_id": 1, "course_id": 1}).json()[0]
    original_status = record["status"]
    new_status = "absent" if original_status == "present" else "present"

    patched = client.patch(f"/api/attendance/{record['id']}", json={"status": new_status}, headers=instructor)
    assert patched.status_code == 200
    assert patched.json()["status"] == new_status
    assert patched.json()["marked_by"] == "Prof. Maya Chen"

    summary_before = client.get("/api/summary").json()["totals"]
    deleted = client.delete(f"/api/attendance/{record['id']}", headers=instructor)
    assert deleted.status_code == 204
    assert client.delete(f"/api/attendance/{record['id']}", headers=instructor).status_code == 404
    assert client.patch(f"/api/attendance/{record['id']}", json={"status": "present"}, headers=instructor).status_code == 404

    summary_after = client.get("/api/summary").json()["totals"]
    assert summary_after["records"] == summary_before["records"] - 1
    if new_status == "present":
        assert summary_after["present"] == summary_before["present"] - 1
    else:
        assert summary_after["absent"] == summary_before["absent"] - 1

    # Invalid status -> 422; unknown record with a valid payload -> 404.
    assert client.patch("/api/attendance/1", json={"status": "maybe"}, headers=instructor).status_code == 422
    assert client.patch("/api/attendance/999999", json={"status": "present"}, headers=instructor).status_code == 404


# --------------------------------------------------------------------------- #
# Summary consistency
# --------------------------------------------------------------------------- #
def test_summary_scoped_to_course_matches_records(client):
    scoped = client.get("/api/summary", params={"course_id": 1}).json()
    assert scoped["course_id"] == 1
    assert scoped["totals"]["students"] == 7
    assert scoped["totals"]["courses"] == 1
    assert scoped["totals"]["enrollments"] == 7
    assert scoped["totals"]["sessions"] == 8
    assert [c["code"] for c in scoped["courses"]] == ["WEB101"]
    assert len(scoped["students"]) == 7

    records = client.get("/api/attendance", params={"course_id": 1}).json()
    present = sum(1 for r in records if r["status"] == "present")
    absent = len(records) - present
    assert scoped["totals"]["present"] == present
    assert scoped["totals"]["absent"] == absent
    assert scoped["totals"]["records"] == len(records) == 56
    assert scoped["totals"]["rate"] == round(present / len(records), 4)
    assert sum(s["present"] for s in scoped["students"]) == present
    assert sum(s["absent"] for s in scoped["students"]) == absent
    course_row = scoped["courses"][0]
    assert (course_row["present"], course_row["absent"], course_row["total"], course_row["rate"], course_row["sessions"]) == (
        present, absent, 56, round(present / 56, 4), 8,
    )
    assert course_row["enrolled_count"] == 7

    assert client.get("/api/summary", params={"course_id": 999}).status_code == 404
    assert client.get("/api/summary", params={"course_id": "abc"}).status_code == 422


def test_summary_student_rows_match_student_endpoint(client):
    summary = client.get("/api/summary").json()
    students = {s["id"]: s for s in client.get("/api/students").json()}
    assert len(summary["students"]) == 12
    for row in summary["students"]:
        student = students[row["student_id"]]
        assert row["full_name"] == student["full_name"]
        assert row["student_code"] == student["student_code"]
        assert (row["present"], row["absent"], row["total"], row["rate"]) == (
            student["attendance"]["present"],
            student["attendance"]["absent"],
            student["attendance"]["total"],
            student["attendance"]["rate"],
        )
        # Overall totals equal the sum of that student's per-course totals.
        assert student["attendance"]["total"] == sum(e["attendance"]["total"] for e in student["enrollments"])

    totals = summary["totals"]
    assert totals["present"] == sum(s["present"] for s in summary["students"]) == sum(c["present"] for c in summary["courses"])
    assert totals["absent"] == sum(s["absent"] for s in summary["students"]) == sum(c["absent"] for c in summary["courses"])
    assert totals["sessions"] == sum(c["sessions"] for c in summary["courses"])
    assert totals["rate"] == round(totals["present"] / totals["records"], 4)


def test_summary_for_new_student_without_records(client, instructor):
    student = new_student(client, instructor)
    enroll(client, instructor, student["id"], 3)

    scoped = client.get("/api/summary", params={"course_id": 3}).json()
    row = next(s for s in scoped["students"] if s["student_id"] == student["id"])
    assert row["present"] == 0 and row["absent"] == 0 and row["total"] == 0 and row["rate"] is None
    assert scoped["totals"]["students"] == 7  # 6 seeded + the new enrollment


# --------------------------------------------------------------------------- #
# Persistence across restarts / reloads
# --------------------------------------------------------------------------- #
def test_data_and_sessions_persist_across_restart(client, instructor):
    created = new_student(client, instructor, name="Katherine Johnson", email="katherine.johnson@student.example.edu")
    enroll(client, instructor, created["id"], 4)
    marked = client.post(
        "/api/attendance",
        json={"student_id": created["id"], "course_id": 4, "date": YESTERDAY, "status": "present"},
        headers=instructor,
    )
    assert marked.status_code == 201
    record_id = marked.json()["id"]

    # Simulate an application restart: re-run startup init + seed on the same DB file.
    database.init_db()
    assert seed_if_empty() is None

    # A completely new client (fresh in-memory state) still sees everything.
    fresh = TestClient(app)
    student = fresh.get(f"/api/students/{created['id']}").json()
    assert student["full_name"] == "Katherine Johnson"
    assert student["attendance"] == {"present": 1, "absent": 0, "total": 1, "rate": 1.0}
    assert fresh.get(f"/api/courses/4").json()["attendance"]["present"] >= 1
    records = fresh.get("/api/attendance", params={"student_id": created["id"]}).json()
    assert [r["id"] for r in records] == [record_id]
    assert fresh.get("/api/summary").json()["totals"]["records"] == 193
    assert len(fresh.get("/api/students").json()) == 13

    # The instructor's session token (stored in SQLite) is still valid after restart.
    assert fresh.get("/api/auth/me", headers=instructor).status_code == 200


# --------------------------------------------------------------------------- #
# Concurrency (FastAPI runs sync dependencies/endpoints on threadpool threads)
# --------------------------------------------------------------------------- #
def test_connection_can_be_used_from_another_thread(client):
    """Regression: a request's connection may be opened, used and closed on
    different threadpool threads, so it must not be bound to its creating thread."""
    import threading

    conn = database.get_db_connection()
    result = {}

    def worker():
        try:
            result["count"] = conn.execute("SELECT COUNT(*) FROM students").fetchone()[0]
        finally:
            conn.close()

    thread = threading.Thread(target=worker)
    thread.start()
    thread.join()
    assert result["count"] == 12


def test_concurrent_requests_are_all_served(client, instructor):
    """Parallel reads and writes (the UI fires several fetches at once) must not
    raise 'SQLite objects created in a thread...' or 'database is locked'."""
    from concurrent.futures import ThreadPoolExecutor

    def browse(_):
        return [
            client.get("/api/courses").status_code,
            client.get("/api/students").status_code,
            client.get("/api/summary").status_code,
            client.get("/api/attendance/roster", params={"course_id": 1, "date": OLD_SESSION}).status_code,
        ]

    def add_student(index):
        return client.post(
            "/api/students",
            json={"full_name": f"Concurrent Student {index}", "email": f"concurrent{index}@student.example.edu"},
            headers=instructor,
        ).status_code

    with ThreadPoolExecutor(max_workers=8) as pool:
        browse_results = list(pool.map(browse, range(6)))
        add_results = list(pool.map(add_student, range(6)))

    assert all(code == 200 for round_codes in browse_results for code in round_codes), browse_results
    assert add_results == [201] * 6
    assert len(client.get("/api/students").json()) == 18  # 12 seeded + 6 concurrent creates
