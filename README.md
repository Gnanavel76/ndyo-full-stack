# NDyo Training Institute — Records & Attendance Portal

**Live Preview: [https://web-production-138f8041.up.railway.app/](https://web-production-138f8041.up.railway.app/)**

## Introduction

A lightweight records and attendance portal for a **fictional** training institute, built with **FastAPI**, **SQLite**, and modular **vanilla HTML/CSS/JavaScript** (no build step, no external framework).

- **Instructors** can manage students, courses, enrollments, and mark/edit/delete attendance (single or bulk roster).
- **Students** can log in via the role dropdown and view **only their own** record, enrolled courses, and attendance history.
- Authentication uses **server-side SQLite sessions** stored in an `HttpOnly`, `SameSite=lax` cookie (`nti_session`).

---

## How to run the app

Requirements: **Python 3.10+** (PowerShell commands from the project root):

```powershell
# 1. Create a virtual environment (skip if venv/ already exists)
python -m venv venv

# 2. Install dependencies
.\venv\Scripts\python.exe -m pip install -r requirements.txt

# 3. Start the server
.\venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

- **App:** http://127.0.0.1:8000/
- **Swagger API docs:** http://127.0.0.1:8000/docs

On first start, the app creates `backend/db/app.db`, initializes the schema, and seeds fictional sample data automatically. To reset the database, stop the server, delete `backend/db/app.db*`, and start it again.

---

## Database Schema

The portal uses a single SQLite database (`backend/db/app.db` by default, or `DATABASE_PATH`) with WAL mode and `PRAGMA foreign_keys = ON`.

```mermaid
erDiagram
    users ||--o{ sessions : has
    users ||--o| students : "linked to"
    users ||--o{ courses : teaches
    users ||--o{ attendance : "marked_by"
    students ||--o{ enrollments : has
    courses ||--o{ enrollments : has
    students ||--o{ attendance : has
    courses ||--o{ attendance : has

    users {
        INTEGER id PK
        TEXT email UK "NOT NULL, COLLATE NOCASE"
        TEXT password_hash "NOT NULL"
        TEXT full_name "NOT NULL"
        TEXT phone
        TEXT role "instructor | student"
        TEXT created_at "NOT NULL"
    }

    sessions {
        TEXT token PK
        INTEGER user_id FK "REFERENCES users(id) ON DELETE CASCADE"
        TEXT created_at "NOT NULL"
        TEXT expires_at "NOT NULL"
    }

    students {
        INTEGER id PK
        INTEGER user_id FK, UK "REFERENCES users(id) ON DELETE CASCADE"
        TEXT student_code UK "NOT NULL, COLLATE NOCASE"
        TEXT created_at "NOT NULL"
    }

    courses {
        INTEGER id PK
        TEXT code UK "NOT NULL, COLLATE NOCASE"
        TEXT title "NOT NULL"
        INTEGER instructor_id FK "REFERENCES users(id) ON DELETE RESTRICT"
        TEXT schedule "DEFAULT ''"
        TEXT created_at "NOT NULL"
    }

    enrollments {
        INTEGER id PK
        INTEGER student_id FK "REFERENCES students(id) ON DELETE CASCADE"
        INTEGER course_id FK "REFERENCES courses(id) ON DELETE CASCADE"
        TEXT enrolled_at "NOT NULL"
    }

    attendance {
        INTEGER id PK
        INTEGER student_id FK "REFERENCES students(id) ON DELETE CASCADE"
        INTEGER course_id FK "REFERENCES courses(id) ON DELETE CASCADE"
        TEXT date "NOT NULL"
        TEXT status "present | absent"
        INTEGER marked_by FK "REFERENCES users(id) ON DELETE SET NULL"
        TEXT updated_at "NOT NULL"
    }
```

See [backend/database.py](backend/database.py) for the exact SQL DDL.
