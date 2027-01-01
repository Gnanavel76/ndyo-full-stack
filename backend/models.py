"""Pydantic request/response schemas and input validation rules."""

import re
from datetime import date as Date
from typing import Literal

from pydantic import BaseModel, Field, field_validator

AttendanceStatus = Literal["present", "absent"]

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[A-Za-z]{2,}$")
COURSE_CODE_RE = re.compile(r"^[A-Z]{2,5}-?\d{2,4}$")
PHONE_RE = re.compile(r"^[0-9+()\-.\s]{7,20}$")


def _collapse(value: str) -> str:
    """Trim ends and collapse internal runs of whitespace."""
    return " ".join(value.split())


# --------------------------------------------------------------------------- #
# Auth
# --------------------------------------------------------------------------- #
class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=120)
    password: str = Field(min_length=1, max_length=100)


class UserOut(BaseModel):
    id: int
    email: str
    full_name: str
    phone: str | None = None
    role: Literal["instructor", "student"]
    student_id: int | None = None


class LoginInstructorOption(BaseModel):
    id: int
    email: str
    full_name: str


class LoginStudentOption(BaseModel):
    id: int
    student_code: str
    full_name: str
    email: str


class LoginOptionsOut(BaseModel):
    instructors: list[LoginInstructorOption]
    students: list[LoginStudentOption]


class LoginResponse(BaseModel):
    expires_at: str
    user: UserOut


class MessageOut(BaseModel):
    detail: str


# --------------------------------------------------------------------------- #
# Students
# --------------------------------------------------------------------------- #
class StudentPayload(BaseModel):
    """Fields shared by student create and update (full replace)."""

    full_name: str = Field(min_length=2, max_length=80)
    email: str = Field(min_length=5, max_length=120)
    phone: str | None = Field(default=None, max_length=20)

    @field_validator("full_name")
    @classmethod
    def validate_full_name(cls, value: str) -> str:
        cleaned = _collapse(value)
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters.")
        if len(cleaned) > 80:
            raise ValueError("Full name must be at most 80 characters.")
        if not any(ch.isalpha() for ch in cleaned):
            raise ValueError("Full name must contain letters.")
        return cleaned

    @field_validator("email")
    @classmethod
    def validate_email(cls, value: str) -> str:
        cleaned = value.strip().lower()
        if not EMAIL_RE.match(cleaned):
            raise ValueError("Enter a valid email address, e.g. name@student.example.edu.")
        return cleaned

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = _collapse(value)
        if not cleaned:
            return None
        if not PHONE_RE.match(cleaned):
            raise ValueError("Phone may contain digits, spaces and + ( ) - . only (7-20 characters).")
        return cleaned


class StudentCreate(StudentPayload):
    pass


class StudentUpdate(StudentPayload):
    pass


# --------------------------------------------------------------------------- #
# Courses
# --------------------------------------------------------------------------- #
class CoursePayload(BaseModel):
    """Fields shared by course create and update (full replace)."""

    code: str = Field(min_length=3, max_length=12)
    title: str = Field(min_length=2, max_length=100)
    instructor_id: int = Field(gt=0)
    schedule: str = Field(default="", max_length=80)

    @field_validator("code")
    @classmethod
    def validate_code(cls, value: str) -> str:
        # Normalise "cs-150", "CS 150" and "cs150" to the same stored code "CS150"
        # so they cannot be registered twice under different spellings.
        cleaned = re.sub(r"[\s-]+", "", value).upper()
        if not COURSE_CODE_RE.match(cleaned):
            raise ValueError(
                "Course code must be 2-5 letters followed by 2-4 digits, e.g. CS101, WEB101 or MATH2010."
            )
        return cleaned

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = _collapse(value)
        if len(cleaned) < 2:
            raise ValueError("Title must be at least 2 characters.")
        return cleaned

    @field_validator("schedule")
    @classmethod
    def validate_schedule(cls, value: str) -> str:
        return _collapse(value)


class CourseCreate(CoursePayload):
    pass


class CourseUpdate(CoursePayload):
    pass


# --------------------------------------------------------------------------- #
# Enrollments
# --------------------------------------------------------------------------- #
class EnrollmentCreate(BaseModel):
    student_id: int = Field(gt=0)
    course_id: int = Field(gt=0)


# --------------------------------------------------------------------------- #
# Attendance
# --------------------------------------------------------------------------- #
class AttendanceCreate(BaseModel):
    student_id: int = Field(gt=0)
    course_id: int = Field(gt=0)
    date: Date
    status: AttendanceStatus


class AttendanceUpdate(BaseModel):
    status: AttendanceStatus


class RosterItem(BaseModel):
    student_id: int = Field(gt=0)
    status: AttendanceStatus


class RosterSave(BaseModel):
    course_id: int = Field(gt=0)
    date: Date
    records: list[RosterItem] = Field(min_length=1, max_length=500)


# --------------------------------------------------------------------------- #
# Response shapes
# --------------------------------------------------------------------------- #
class AttendanceStats(BaseModel):
    present: int
    absent: int
    total: int
    rate: float | None


class CourseStats(AttendanceStats):
    sessions: int


class StudentEnrollmentOut(BaseModel):
    enrollment_id: int
    course_id: int
    code: str
    title: str
    instructor_id: int
    instructor_name: str
    schedule: str
    enrolled_at: str
    attendance: AttendanceStats


class StudentOut(BaseModel):
    id: int
    student_code: str
    full_name: str
    email: str
    phone: str | None
    created_at: str
    enrollments: list[StudentEnrollmentOut]
    attendance: AttendanceStats


class CourseOut(BaseModel):
    id: int
    code: str
    title: str
    instructor_id: int
    instructor_name: str
    schedule: str
    created_at: str
    enrolled_count: int
    attendance: CourseStats


class RosterStudentOut(BaseModel):
    student_id: int
    student_code: str
    full_name: str
    email: str
    enrolled_at: str
    attendance: AttendanceStats


class CourseDetailOut(CourseOut):
    roster: list[RosterStudentOut]


class EnrollmentOut(BaseModel):
    id: int
    student_id: int
    student_code: str
    student_name: str
    course_id: int
    course_code: str
    course_title: str
    enrolled_at: str


class AttendanceOut(BaseModel):
    id: int
    student_id: int
    student_code: str
    student_name: str
    course_id: int
    course_code: str
    course_title: str
    date: str
    status: AttendanceStatus
    marked_by: str | None
    updated_at: str


class RosterEntryOut(BaseModel):
    student_id: int
    student_code: str
    full_name: str
    status: AttendanceStatus | None
    attendance_id: int | None


class RosterOut(BaseModel):
    course_id: int
    course_code: str
    course_title: str
    date: str
    records: list[RosterEntryOut]


class SummaryTotals(BaseModel):
    students: int
    courses: int
    enrollments: int
    sessions: int
    present: int
    absent: int
    records: int
    rate: float | None


class SummaryStudentOut(BaseModel):
    student_id: int
    student_code: str
    full_name: str
    email: str
    present: int
    absent: int
    total: int
    rate: float | None


class SummaryCourseOut(BaseModel):
    course_id: int
    code: str
    title: str
    enrolled_count: int
    sessions: int
    present: int
    absent: int
    total: int
    rate: float | None


class SummaryOut(BaseModel):
    course_id: int | None
    totals: SummaryTotals
    students: list[SummaryStudentOut]
    courses: list[SummaryCourseOut]
