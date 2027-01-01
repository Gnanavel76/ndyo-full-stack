# API walkthrough — live server

Recorded by `scripts/api_walkthrough.py` against `http://127.0.0.1:8000` on 2027-01-01 (the machine clock when the walkthrough ran). Every request below was sent over HTTP to the running FastAPI application. Responses are the server's real JSON; long lists are abridged with an explicit marker, and session tokens are masked. The walkthrough expects the freshly seeded demo data and removes everything it creates, so the last step shows the summary back at its starting values.

**Contents**

1. Health, public reads and read-only access
2. Mock login and role enforcement
3. Students, courses and enrollments (with validation)
4. Marking attendance: roster and quick entry
5. Attendance totals, filters and edits
6. Delete protections, cleanup and logout

## 1. Health, public reads and read-only access

### 1.1 Health check

Confirms the API is up. The frontend static files are served from the same origin at `/`.

**Request**

```http
GET /api/health

```

**Response** — `HTTP 200 OK`

```json
{
  "status": "ok"
}
```

### 1.2 Overall totals (no login needed)

Anonymous visitors and both roles can read every view. `rate = present / (present + absent)`. The demo data has 12 students in 5 courses with 192 attendance marks.

**Request**

```http
GET /api/summary

```

**Response** — `HTTP 200 OK`

```json
{
  "course_id": null,
  "totals": {
    "students": 12,
    "courses": 5,
    "enrollments": 29,
    "sessions": 32,
    "present": 145,
    "absent": 47,
    "records": 192,
    "rate": 0.7552
  },
  "students": [
    {
      "student_id": 1,
      "student_code": "STU-0001",
      "full_name": "Aisha Patel",
      "email": "aisha.patel@student.example.edu",
      "present": 22,
      "absent": 0,
      "total": 22,
      "rate": 1.0
    },
    "... 11 more item(s) abridged (12 total)"
  ],
  "courses": [
    {
      "course_id": 3,
      "code": "DB210",
      "title": "Relational Databases & SQL",
      "enrolled_count": 6,
      "sessions": 6,
      "present": 29,
      "absent": 7,
      "total": 36,
      "rate": 0.8056
    },
    "... 4 more item(s) abridged (5 total)"
  ]
}
```

### 1.3 Sample data: courses

Course list with enrollment counts and attendance totals. Codes are stored upper-case.

**Request**

```http
GET /api/courses

```

**Response** — `HTTP 200 OK`

```json
[
  {
    "id": 3,
    "code": "DB210",
    "title": "Relational Databases & SQL",
    "instructor_name": "Prof. Sofia Alvarez",
    "schedule": "Mon & Wed · 13:00-14:30",
    "enrolled_count": 6,
    "attendance": {
      "sessions": 6,
      "present": 29,
      "absent": 7,
      "rate": 0.8056
    }
  },
  {
    "id": 4,
    "code": "DSA301",
    "title": "Data Structures & Algorithms",
    "instructor_name": "Dr. Daniel Okafor",
    "schedule": "Tue & Thu · 11:00-12:30",
    "enrolled_count": 6,
    "attendance": {
      "sessions": 6,
      "present": 24,
      "absent": 12,
      "rate": 0.6667
    }
  },
  {
    "id": 2,
    "code": "PY201",
    "title": "Python Programming",
    "instructor_name": "Dr. Daniel Okafor",
    "schedule": "Tue & Thu · 09:00-10:30",
    "enrolled_count": 6,
    "attendance": {
      "sessions": 8,
      "present": 41,
      "absent": 7,
      "rate": 0.8542
    }
  },
  {
    "id": 5,
    "code": "UX110",
    "title": "UX & Responsive Design",
    "instructor_name": "Prof. Maya Chen",
    "schedule": "Fri · 10:00-13:00",
    "enrolled_count": 4,
    "attendance": {
      "sessions": 4,
      "present": 11,
      "absent": 5,
      "rate": 0.6875
    }
  },
  {
    "id": 1,
    "code": "WEB101",
    "title": "Web Foundations: HTML, CSS & JavaScript",
    "instructor_name": "Prof. Maya Chen",
    "schedule": "Mon & Wed · 10:00-11:30",
    "enrolled_count": 7,
    "attendance": {
      "sessions": 8,
      "present": 40,
      "absent": 16,
      "rate": 0.7143
    }
  }
]
```

## 2. Mock login and role enforcement

The UI offers two buttons, **Login as Student** and **Login as Instructor**. Each sends username/password to `POST /api/auth/login`; the server verifies the password hash and returns a session token that the browser stores and sends as `Authorization: Bearer <token>`.

### 2.1 Wrong password is rejected

The demo accounts live in `backend/seed.py`. A wrong password returns 401 with a generic message.

**Request**

```http
POST /api/auth/login
Content-Type: application/json

{
  "username": "instructor",
  "password": "not-the-password"
}
```

**Response** — `HTTP 401 Unauthorized`

```json
{
  "detail": "Invalid username or password."
}
```

### 2.2 Login as Student

Returns a session token (valid 24 hours) and the user profile. The token is masked here; the real response contains a 43-character random token that the frontend stores in `localStorage` under `nti_portal_token`.

**Request**

```http
POST /api/auth/login
Content-Type: application/json

{
  "username": "student",
  "password": "student123"
}
```

**Response** — `HTTP 200 OK`

```json
{
  "token": "<session token - masked in this document>",
  "expires_at": "2027-01-02T06:46:08+00:00",
  "user": {
    "id": 2,
    "username": "student",
    "name": "Jordan Lee",
    "role": "student"
  }
}
```

### 2.3 Student can read

The student role is read-only but can view every list and report.

**Request**

```http
GET /api/students?course_id=1
Authorization: Bearer <student token>

```

**Response** — `HTTP 200 OK`

```json
[
  "STU-0001 Aisha Patel <aisha.patel@student.example.edu>",
  "STU-0004 Carlos Mendoza <carlos.mendoza@student.example.edu>",
  "STU-0005 Fatima Al-Sayed <fatima.alsayed@student.example.edu>",
  "STU-0002 Liam O'Connor <liam.oconnor@student.example.edu>",
  "STU-0003 Mei Lin <mei.lin@student.example.edu>",
  "STU-0006 Noah Bergstrom <noah.bergstrom@student.example.edu>",
  "STU-0007 Priya Sharma <priya.sharma@student.example.edu>"
]
```

### 2.4 Student cannot edit

Every write endpoint rejects a student token with 403. The UI hides the edit controls too, but the server is the real gate.

**Request**

```http
POST /api/students
Authorization: Bearer <student token>
Content-Type: application/json

{
  "full_name": "Blocked Attempt",
  "email": "blocked@student.example.edu"
}
```

**Response** — `HTTP 403 Forbidden`

```json
{
  "detail": "Instructor role required for this action."
}
```

### 2.5 Anonymous writes are rejected

No token at all returns 401.

**Request**

```http
POST /api/students
Content-Type: application/json

{
  "full_name": "Anonymous Attempt",
  "email": "anon@student.example.edu"
}
```

**Response** — `HTTP 401 Unauthorized`

```json
{
  "detail": "Authentication required. Log in as an instructor to make changes."
}
```

### 2.6 Login as Instructor

The instructor session unlocks all write endpoints.

**Request**

```http
POST /api/auth/login
Content-Type: application/json

{
  "username": "instructor",
  "password": "instructor123"
}
```

**Response** — `HTTP 200 OK`

```json
{
  "token": "<session token - masked in this document>",
  "expires_at": "2027-01-02T06:46:08+00:00",
  "user": {
    "id": 1,
    "username": "instructor",
    "name": "Prof. Maya Chen",
    "role": "instructor"
  }
}
```

## 3. Students, courses and enrollments (with validation)

### 3.1 Add a student

The student code is generated automatically from the next available id (`STU-0013` here). Email is lower-cased and must be unique.

**Request**

```http
POST /api/students
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "full_name": "Ada Lovelace",
  "email": "Ada.Lovelace@student.example.edu",
  "phone": "+1 555 0199"
}
```

**Response** — `HTTP 201 Created`

```json
{
  "id": 13,
  "student_code": "STU-0013",
  "full_name": "Ada Lovelace",
  "email": "ada.lovelace@student.example.edu",
  "phone": "+1 555 0199",
  "created_at": "2027-01-01T06:46:08+00:00",
  "enrollments": [],
  "attendance": {
    "present": 0,
    "absent": 0,
    "total": 0,
    "rate": null
  }
}
```

### 3.2 Invalid student input is rejected

Field validation runs on the server (Pydantic). A one-character name and a malformed email are both rejected with 422 before anything is written.

**Request**

```http
POST /api/students
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "full_name": "A",
  "email": "not-an-email",
  "phone": "abc"
}
```

**Response** — `HTTP 422 Unprocessable Content`

```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": [
        "body",
        "full_name"
      ],
      "msg": "String should have at least 2 characters",
      "input": "A",
      "ctx": {
        "min_length": 2
      }
    },
    {
      "type": "value_error",
      "loc": [
        "body",
        "email"
      ],
      "msg": "Value error, Enter a valid email address, e.g. name@student.example.edu.",
      "input": "not-an-email",
      "ctx": {
        "error": {}
      }
    },
    "... 1 more item(s) abridged (3 total)"
  ]
}
```

### 3.3 Duplicate email is rejected

Email comparison is case-insensitive, so the same address in a different case conflicts (409).

**Request**

```http
POST /api/students
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "full_name": "Ada Clone",
  "email": "ADA.LOVELACE@student.example.edu"
}
```

**Response** — `HTTP 409 Conflict`

```json
{
  "detail": "A student with email \"ada.lovelace@student.example.edu\" already exists."
}
```

### 3.4 Add a course; the code is normalised

The code `cs-150` is stored as `CS150`. Codes must be 2–5 letters followed by 2–4 digits.

**Request**

```http
POST /api/courses
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "code": "cs-150",
  "title": "Intro to Computer Science",
  "instructor_name": "Prof. Maya Chen",
  "schedule": "Fri · 09:00-10:00"
}
```

**Response** — `HTTP 201 Created`

```json
{
  "id": 6,
  "code": "CS150",
  "title": "Intro to Computer Science",
  "instructor_name": "Prof. Maya Chen",
  "schedule": "Fri · 09:00-10:00",
  "created_at": "2027-01-01T06:46:08+00:00",
  "enrolled_count": 0,
  "attendance": {
    "present": 0,
    "absent": 0,
    "total": 0,
    "rate": null,
    "sessions": 0
  },
  "roster": []
}
```

### 3.5 Invalid course code is rejected

`CS` has no digits, so the server answers 422 with a readable message.

**Request**

```http
POST /api/courses
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "code": "CS",
  "title": "Too Short",
  "instructor_name": "Prof. Maya Chen"
}
```

**Response** — `HTTP 422 Unprocessable Content`

```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": [
        "body",
        "code"
      ],
      "msg": "String should have at least 3 characters",
      "input": "CS",
      "ctx": {
        "min_length": 3
      }
    }
  ]
}
```

### 3.6 Duplicate course code is rejected

`WEB101` already exists, so creating it again returns 409.

**Request**

```http
POST /api/courses
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "code": "web101",
  "title": "Duplicate",
  "instructor_name": "Prof. Maya Chen"
}
```

**Response** — `HTTP 409 Conflict`

```json
{
  "detail": "Course code \"WEB101\" already exists."
}
```

### 3.7 Unknown IDs return 404

Unknown student and course IDs are reported as 404 on both detail and enrollment endpoints.

**Request**

```http
GET /api/students/9999

```

**Response** — `HTTP 404 Not Found`

```json
{
  "detail": "Student 9999 not found."
}
```

### 3.8 Enrolling an unknown student is rejected

Enrollments are validated against both tables before anything is inserted.

**Request**

```http
POST /api/enrollments
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 9999,
  "course_id": 1
}
```

**Response** — `HTTP 404 Not Found`

```json
{
  "detail": "Student 9999 not found."
}
```

### 3.9 Enroll Ada in WEB101

Creates the student–course link and returns it with the course code and title.

**Request**

```http
POST /api/enrollments
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 13,
  "course_id": 1
}
```

**Response** — `HTTP 201 Created`

```json
{
  "id": 30,
  "student_id": 13,
  "student_code": "STU-0013",
  "student_name": "Ada Lovelace",
  "course_id": 1,
  "course_code": "WEB101",
  "course_title": "Web Foundations: HTML, CSS & JavaScript",
  "enrolled_at": "2027-01-01T06:46:08+00:00"
}
```

### 3.10 Enroll Ada in CS150

A student can be enrolled in several courses.

**Request**

```http
POST /api/enrollments
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 13,
  "course_id": 6
}
```

**Response** — `HTTP 201 Created`

```json
{
  "id": 31,
  "student_id": 13,
  "student_code": "STU-0013",
  "student_name": "Ada Lovelace",
  "course_id": 6,
  "course_code": "CS150",
  "course_title": "Intro to Computer Science",
  "enrolled_at": "2027-01-01T06:46:08+00:00"
}
```

### 3.11 Duplicate enrollment is rejected

The same student–course pair cannot be added twice (409).

**Request**

```http
POST /api/enrollments
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 13,
  "course_id": 1
}
```

**Response** — `HTTP 409 Conflict`

```json
{
  "detail": "Student is already enrolled in this course."
}
```

### 3.12 Student record with course enrollments

The detail endpoint returns the student's enrollments with per-course attendance totals (new enrollments start with no marks, so `rate` is null).

**Request**

```http
GET /api/students/13

```

**Response** — `HTTP 200 OK`

```json
{
  "id": 13,
  "student_code": "STU-0013",
  "full_name": "Ada Lovelace",
  "email": "ada.lovelace@student.example.edu",
  "phone": "+1 555 0199",
  "created_at": "2027-01-01T06:46:08+00:00",
  "enrollments": [
    {
      "enrollment_id": 31,
      "course_id": 6,
      "code": "CS150",
      "title": "Intro to Computer Science",
      "instructor_name": "Prof. Maya Chen",
      "schedule": "Fri · 09:00-10:00",
      "enrolled_at": "2027-01-01T06:46:08+00:00",
      "attendance": {
        "present": 0,
        "absent": 0,
        "total": 0,
        "rate": null
      }
    },
    {
      "enrollment_id": 30,
      "course_id": 1,
      "code": "WEB101",
      "title": "Web Foundations: HTML, CSS & JavaScript",
      "instructor_name": "Prof. Maya Chen",
      "schedule": "Mon & Wed · 10:00-11:30",
      "enrolled_at": "2027-01-01T06:46:08+00:00",
      "attendance": {
        "present": 0,
        "absent": 0,
        "total": 0,
        "rate": null
      }
    }
  ],
  "attendance": {
    "present": 0,
    "absent": 0,
    "total": 0,
    "rate": null
  }
}
```

### 3.13 Search and course filter

`q` matches name, code or email (case-insensitive, wildcards escaped); `course_id` keeps only students enrolled in that course. Here: search `ada` within WEB101.

**Request**

```http
GET /api/students?q=ada&course_id=1

```

**Response** — `HTTP 200 OK`

```json
[
  {
    "id": 13,
    "student_code": "STU-0013",
    "full_name": "Ada Lovelace",
    "email": "ada.lovelace@student.example.edu",
    "phone": "+1 555 0199",
    "created_at": "2027-01-01T06:46:08+00:00",
    "enrollments": [
      {
        "enrollment_id": 30,
        "course_id": 1,
        "code": "WEB101",
        "title": "Web Foundations: HTML, CSS & JavaScript",
        "instructor_name": "Prof. Maya Chen",
        "schedule": "Mon & Wed · 10:00-11:30",
        "enrolled_at": "2027-01-01T06:46:08+00:00",
        "attendance": {
          "present": 0,
          "absent": 0,
          "total": 0,
          "rate": null
        }
      }
    ],
    "attendance": {
      "present": 0,
      "absent": 0,
      "total": 0,
      "rate": null
    }
  }
]
```

## 4. Marking attendance: roster and quick entry

Attendance has two statuses, **present** and **absent**; there is one record per student, course and date. Dates in the future are refused. Both marking flows are shown below.

### 4.1 Roster for WEB101 on 2026-12-26 (a past Saturday)

The roster lists every student enrolled in the course with their mark for that date. Saturday 26 December 2026 is the most recent Saturday before today and has no seeded session, so all 8 students (7 seeded + Ada) are unmarked.

**Request**

```http
GET /api/attendance/roster?course_id=1&date=2026-12-26

```

**Response** — `HTTP 200 OK`

```json
{
  "course_id": 1,
  "course_code": "WEB101",
  "course_title": "Web Foundations: HTML, CSS & JavaScript",
  "date": "2026-12-26",
  "records": [
    "STU-0013 Ada Lovelace — unmarked",
    "STU-0001 Aisha Patel — unmarked",
    "STU-0004 Carlos Mendoza — unmarked",
    "STU-0005 Fatima Al-Sayed — unmarked",
    "STU-0002 Liam O'Connor — unmarked",
    "STU-0003 Mei Lin — unmarked",
    "STU-0006 Noah Bergstrom — unmarked",
    "STU-0007 Priya Sharma — unmarked"
  ]
}
```

### 4.2 Save the whole roster in one atomic request

The instructor picked **All present**, then switched Ada to **Absent**, and pressed Save. The roster endpoint validates every record first and then upserts them in one transaction, so a bad record cannot leave a half-saved session.

**Request**

```http
PUT /api/attendance/roster
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "course_id": 1,
  "date": "2026-12-26",
  "records": [
    {
      "student_id": 13,
      "status": "absent"
    },
    {
      "student_id": 1,
      "status": "present"
    },
    {
      "student_id": 4,
      "status": "present"
    },
    {
      "student_id": 5,
      "status": "present"
    },
    {
      "student_id": 2,
      "status": "present"
    },
    {
      "student_id": 3,
      "status": "present"
    },
    {
      "student_id": 6,
      "status": "present"
    },
    {
      "student_id": 7,
      "status": "present"
    }
  ]
}
```

**Response** — `HTTP 200 OK`

```json
{
  "course_id": 1,
  "course_code": "WEB101",
  "course_title": "Web Foundations: HTML, CSS & JavaScript",
  "date": "2026-12-26",
  "records": [
    "STU-0013 Ada Lovelace — absent",
    "STU-0001 Aisha Patel — present",
    "STU-0004 Carlos Mendoza — present",
    "STU-0005 Fatima Al-Sayed — present",
    "STU-0002 Liam O'Connor — present",
    "STU-0003 Mei Lin — present",
    "STU-0006 Noah Bergstrom — present",
    "STU-0007 Priya Sharma — present"
  ]
}
```

### 4.3 Roster now shows the saved marks

Reloading the same course and date returns the stored statuses, so the checkboxes come back pre-selected.

**Request**

```http
GET /api/attendance/roster?course_id=1&date=2026-12-26

```

**Response** — `HTTP 200 OK`

```json
{
  "course_id": 1,
  "course_code": "WEB101",
  "course_title": "Web Foundations: HTML, CSS & JavaScript",
  "date": "2026-12-26",
  "records": [
    "STU-0013 Ada Lovelace — absent (record #193)",
    "STU-0001 Aisha Patel — present (record #194)",
    "STU-0004 Carlos Mendoza — present (record #195)",
    "STU-0005 Fatima Al-Sayed — present (record #196)",
    "STU-0002 Liam O'Connor — present (record #197)",
    "STU-0003 Mei Lin — present (record #198)",
    "STU-0006 Noah Bergstrom — present (record #199)",
    "STU-0007 Priya Sharma — present (record #200)"
  ]
}
```

### 4.4 Quick single-student mark: create (2026-12-19)

The quick form posts one student, course, date and status. A new mark returns **201 Created**.

**Request**

```http
POST /api/attendance
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 13,
  "course_id": 1,
  "date": "2026-12-19",
  "status": "present"
}
```

**Response** — `HTTP 201 Created`

```json
{
  "id": 201,
  "student_id": 13,
  "student_code": "STU-0013",
  "student_name": "Ada Lovelace",
  "course_id": 1,
  "course_code": "WEB101",
  "course_title": "Web Foundations: HTML, CSS & JavaScript",
  "date": "2026-12-19",
  "status": "present",
  "marked_by": "Prof. Maya Chen",
  "updated_at": "2027-01-01T06:46:09+00:00"
}
```

### 4.5 Quick mark again: the same key updates the existing record

Sending the same student + course + date with a different status does not create a duplicate: the record is updated in place and the server answers **200 OK** instead of 201.

**Request**

```http
POST /api/attendance
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 13,
  "course_id": 1,
  "date": "2026-12-19",
  "status": "absent"
}
```

**Response** — `HTTP 200 OK`

```json
{
  "id": 201,
  "student_id": 13,
  "student_code": "STU-0013",
  "student_name": "Ada Lovelace",
  "course_id": 1,
  "course_code": "WEB101",
  "course_title": "Web Foundations: HTML, CSS & JavaScript",
  "date": "2026-12-19",
  "status": "absent",
  "marked_by": "Prof. Maya Chen",
  "updated_at": "2027-01-01T06:46:09+00:00"
}
```

### 4.6 Future dates are refused

Attendance can only be recorded for today or earlier.

**Request**

```http
POST /api/attendance
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 13,
  "course_id": 1,
  "date": "2027-01-08",
  "status": "present"
}
```

**Response** — `HTTP 400 Bad Request`

```json
{
  "detail": "Attendance cannot be marked for a future date (2027-01-08). Today is 2027-01-01."
}
```

### 4.7 Attendance for a non-enrolled course is refused

Ada is not enrolled in PY201, so marking her there returns 400.

**Request**

```http
POST /api/attendance
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 13,
  "course_id": 2,
  "date": "2026-12-19",
  "status": "present"
}
```

**Response** — `HTTP 400 Bad Request`

```json
{
  "detail": "Ada Lovelace is not enrolled in PY201."
}
```

### 4.8 Unknown student on a mark is a 404

Unknown IDs return 404 rather than a validation error.

**Request**

```http
POST /api/attendance
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "student_id": 9999,
  "course_id": 1,
  "date": "2026-12-19",
  "status": "present"
}
```

**Response** — `HTTP 404 Not Found`

```json
{
  "detail": "Student 9999 not found."
}
```

## 5. Attendance totals, filters and edits

### 5.1 Filter records by student

Ada has two marks so far: Absent on the roster session and Absent from the quick form.

**Request**

```http
GET /api/attendance?student_id=13

```

**Response** — `HTTP 200 OK`

```json
[
  {
    "id": 193,
    "date": "2026-12-26",
    "student_code": "STU-0013",
    "course_code": "WEB101",
    "status": "absent",
    "marked_by": "Prof. Maya Chen",
    "updated_at": "2027-01-01T06:46:08+00:00"
  },
  {
    "id": 201,
    "date": "2026-12-19",
    "student_code": "STU-0013",
    "course_code": "WEB101",
    "status": "absent",
    "marked_by": "Prof. Maya Chen",
    "updated_at": "2027-01-01T06:46:09+00:00"
  }
]
```

### 5.2 Combine filters (student + status + date range)

Filters can be combined: `course_id`, `student_id`, `status`, `from`, `to`. Only the `absent` mark inside the range is returned.

**Request**

```http
GET /api/attendance?student_id=13&status=absent&from=2026-12-19&to=2026-12-26

```

**Response** — `HTTP 200 OK`

```json
[
  "record #193: 2026-12-26 WEB101 absent",
  "record #201: 2026-12-19 WEB101 absent"
]
```

### 5.3 Inverted date range is rejected

`from` must be on or before `to`; otherwise 400.

**Request**

```http
GET /api/attendance?student_id=13&from=2026-12-26&to=2026-12-19

```

**Response** — `HTTP 400 Bad Request`

```json
{
  "detail": "The 'from' date must be on or before the 'to' date."
}
```

### 5.4 Correction: toggle a record to present

The instructor corrects the roster mark for Ada on the Saturday session (PATCH).

**Request**

```http
PATCH /api/attendance/193
Authorization: Bearer <instructor token>
Content-Type: application/json

{
  "status": "present"
}
```

**Response** — `HTTP 200 OK`

```json
{
  "id": 193,
  "student_id": 13,
  "student_code": "STU-0013",
  "student_name": "Ada Lovelace",
  "course_id": 1,
  "course_code": "WEB101",
  "course_title": "Web Foundations: HTML, CSS & JavaScript",
  "date": "2026-12-26",
  "status": "present",
  "marked_by": "Prof. Maya Chen",
  "updated_at": "2027-01-01T06:46:09+00:00"
}
```

### 5.5 Totals per student and per course

After the correction Ada has 1 present and 1 absent in WEB101 (50%). The out-of-scope enrollment in CS150 has no marks yet. The course-scoped summary lists WEB101 with all 8 enrolled students.

**Request**

```http
GET /api/students/13

```

**Response** — `HTTP 200 OK`

```json
{
  "student_code": "STU-0013",
  "full_name": "Ada Lovelace",
  "attendance": {
    "present": 1,
    "absent": 1,
    "total": 2,
    "rate": 0.5
  },
  "enrollments": [
    {
      "code": "CS150",
      "attendance": {
        "present": 0,
        "absent": 0,
        "total": 0,
        "rate": null
      }
    },
    {
      "code": "WEB101",
      "attendance": {
        "present": 1,
        "absent": 1,
        "total": 2,
        "rate": 0.5
      }
    }
  ]
}
```

### 5.6 Course-scoped summary

`GET /api/summary?course_id=` scopes every total to one course; this is what the dashboard's course filter uses.

**Request**

```http
GET /api/summary?course_id=1

```

**Response** — `HTTP 200 OK`

```json
{
  "course_id": 1,
  "totals": {
    "students": 8,
    "courses": 1,
    "enrollments": 8,
    "sessions": 10,
    "present": 48,
    "absent": 17,
    "records": 65,
    "rate": 0.7385
  },
  "courses": [
    {
      "course_id": 1,
      "code": "WEB101",
      "title": "Web Foundations: HTML, CSS & JavaScript",
      "enrolled_count": 8,
      "sessions": 10,
      "present": 48,
      "absent": 17,
      "total": 65,
      "rate": 0.7385
    }
  ],
  "students": [
    "STU-0013 Ada Lovelace — present 1, absent 1, rate 0.5",
    "STU-0001 Aisha Patel — present 9, absent 0, rate 1.0",
    "STU-0004 Carlos Mendoza — present 6, absent 3, rate 0.6667",
    "STU-0005 Fatima Al-Sayed — present 7, absent 2, rate 0.7778",
    "STU-0002 Liam O'Connor — present 8, absent 1, rate 0.8889",
    "STU-0003 Mei Lin — present 8, absent 1, rate 0.8889",
    "STU-0006 Noah Bergstrom — present 5, absent 4, rate 0.5556",
    "STU-0007 Priya Sharma — present 4, absent 5, rate 0.4444"
  ]
}
```

### 5.7 Delete one attendance record

The quick-form mark on the earlier Saturday is removed. Deleting is a hard delete; the student simply shows as unmarked for that session.

**Request**

```http
DELETE /api/attendance/201
Authorization: Bearer <instructor token>

```

**Response** — `HTTP 204 No Content`

_(empty body)_

## 6. Delete protections, cleanup and logout

### 6.1 A course with enrollments cannot be deleted

WEB101 still has 8 enrolled students, so the delete is refused (409) and the message explains what to do first.

**Request**

```http
DELETE /api/courses/1
Authorization: Bearer <instructor token>

```

**Response** — `HTTP 409 Conflict`

```json
{
  "detail": "Cannot delete WEB101: 8 student(s) are still enrolled. Remove the enrollments first."
}
```

### 6.2 A student with attendance history cannot be deleted

Ada has an attendance record in WEB101, so deleting her is refused (409).

**Request**

```http
DELETE /api/students/13
Authorization: Bearer <instructor token>

```

**Response** — `HTTP 409 Conflict`

```json
{
  "detail": "Cannot delete Ada Lovelace: 1 attendance record(s) exist for this student. Delete those records first."
}
```

### 6.3 Removing an enrollment also removes that course's attendance

Removing Ada from WEB101 deletes her WEB101 marks with it; her CS150 enrollment is untouched.

**Request**

```http
DELETE /api/enrollments/30
Authorization: Bearer <instructor token>

```

**Response** — `HTTP 204 No Content`

_(empty body)_

### 6.4 Student record after the enrollment is removed

Only the CS150 enrollment remains and the overall attendance is back to zero marks.

**Request**

```http
GET /api/students/13

```

**Response** — `HTTP 200 OK`

```json
{
  "id": 13,
  "student_code": "STU-0013",
  "full_name": "Ada Lovelace",
  "email": "ada.lovelace@student.example.edu",
  "phone": "+1 555 0199",
  "created_at": "2027-01-01T06:46:08+00:00",
  "enrollments": [
    {
      "enrollment_id": 31,
      "course_id": 6,
      "code": "CS150",
      "title": "Intro to Computer Science",
      "instructor_name": "Prof. Maya Chen",
      "schedule": "Fri · 09:00-10:00",
      "enrolled_at": "2027-01-01T06:46:08+00:00",
      "attendance": {
        "present": 0,
        "absent": 0,
        "total": 0,
        "rate": null
      }
    }
  ],
  "attendance": {
    "present": 0,
    "absent": 0,
    "total": 0,
    "rate": null
  }
}
```

### 6.5 Now the student can be deleted

With no attendance history left, deleting Ada succeeds (204). Her code is not reused: the next student created would be `STU-0014`.

**Request**

```http
DELETE /api/students/13
Authorization: Bearer <instructor token>

```

**Response** — `HTTP 204 No Content`

_(empty body)_

### 6.6 The empty course can be deleted

CS150 has no enrollments, so it can be removed as well.

**Request**

```http
DELETE /api/courses/6
Authorization: Bearer <instructor token>

```

**Response** — `HTTP 204 No Content`

_(empty body)_

### 6.7 Cleanup of the remaining walkthrough marks

To leave the demo database exactly as it started, the script deletes the 7 remaining WEB101 roster marks it created in step 4.2 with `DELETE /api/attendance/{id}` (each returned `HTTP 204 No Content`).

### 6.8 Logout invalidates the session token

`POST /api/auth/logout` deletes the session row on the server.

**Request**

```http
POST /api/auth/logout
Authorization: Bearer <instructor token>

```

**Response** — `HTTP 200 OK`

```json
{
  "detail": "Logged out."
}
```

### 6.9 The logged-out token no longer works

Reusing the token after logout returns 401, so a stolen or cached token cannot outlive the session.

**Request**

```http
GET /api/auth/me
Authorization: Bearer <logged-out instructor token>

```

**Response** — `HTTP 401 Unauthorized`

```json
{
  "detail": "Invalid or expired session. Please log in again."
}
```

### 6.10 Final summary equals the starting summary

Every walkthrough change was cleaned up: 12 students, 5 courses, 29 enrollments, 192 attendance marks, rate 76% (145 present, 47 absent) — identical to step 1.2.

**Request**

```http
GET /api/summary

```

**Response** — `HTTP 200 OK`

```json
{
  "course_id": null,
  "totals": {
    "students": 12,
    "courses": 5,
    "enrollments": 29,
    "sessions": 32,
    "present": 145,
    "absent": 47,
    "records": 192,
    "rate": 0.7552
  },
  "students": [
    {
      "student_id": 1,
      "student_code": "STU-0001",
      "full_name": "Aisha Patel",
      "email": "aisha.patel@student.example.edu",
      "present": 22,
      "absent": 0,
      "total": 22,
      "rate": 1.0
    },
    "... 11 more item(s) abridged (12 total)"
  ],
  "courses": [
    {
      "course_id": 3,
      "code": "DB210",
      "title": "Relational Databases & SQL",
      "enrolled_count": 6,
      "sessions": 6,
      "present": 29,
      "absent": 7,
      "total": 36,
      "rate": 0.8056
    },
    "... 4 more item(s) abridged (5 total)"
  ]
}
```

**Result:** the final `totals` object is identical to the one in step 1.2, confirming the walkthrough is repeatable and the API enforces its rules consistently.
