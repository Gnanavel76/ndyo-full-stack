"""FastAPI application entry point for the training institute portal.

Run from the project root with:
    venv\\Scripts\\python -m uvicorn backend.main:app --reload
"""

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from backend.database import init_db
from backend.routers import attendance, auth, courses, enrollments, students, summary
from backend.seed import seed_if_empty

app = FastAPI(
    title="NDyo Training Institute - Records & Attendance API",
    version="1.0.0",
)

# Create tables and load fictional sample data on first run.
init_db()
seed_if_empty()

# API routes (registered before the static frontend so /api/* always wins).
app.include_router(auth.router)
app.include_router(students.router)
app.include_router(courses.router)
app.include_router(enrollments.router)
app.include_router(attendance.router)
app.include_router(summary.router)


@app.get("/api/health", tags=["Meta"])
def health():
    return {"status": "ok"}


# Serve the vanilla HTML/CSS/JS frontend.
frontend_dir = Path(__file__).resolve().parent.parent / "frontend"
app.mount("/", StaticFiles(directory=frontend_dir, html=True), name="frontend")
