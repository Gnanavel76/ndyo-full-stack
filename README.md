# NDyo Training Institute — Records & Attendance Portal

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
