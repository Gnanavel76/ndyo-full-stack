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

---

## Deploy to Railway

This repository includes `railway.json` and `Procfile`, so Railway can build and run the app directly from `requirements.txt` (serving both `/api/*` and the static frontend on a single port):

1. Push the repository to GitHub and create a new Railway project from it.
2. Railway will automatically detect Python, install `requirements.txt`, start `uvicorn` bound to `0.0.0.0:$PORT`, and check `/api/health`.
3. *(Recommended)* Set environment variables in Railway:
   - `COOKIE_SECURE=true` *(default; marks the `nti_session` cookie as HTTPS-only)*
   - `DATABASE_PATH=/data/app.db` — persists SQLite data when you attach a **Railway Volume** mounted at `/data`. (Without a volume, data resets on redeploy.)
4. Generate a public domain under **Settings → Networking**.

For local development, `DATABASE_PATH` defaults to `backend/db/app.db` and `COOKIE_SECURE` defaults to `true`. If your local browser or HTTP client does not send `Secure` cookies over `http://127.0.0.1:8000`, set `$env:COOKIE_SECURE="false"` before starting `uvicorn`. See `.env.example` for reference.
