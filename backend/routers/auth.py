"""Login / logout / who-am-I endpoints using email + server-side sessions."""

from fastapi import APIRouter, Cookie, Depends, HTTPException, Response, status

from backend.database import get_db
from backend.models import (
    LoginOptionsOut,
    LoginRequest,
    LoginResponse,
    MessageOut,
    UserOut,
)
from backend.security import (
    COOKIE_SECURE,
    SESSION_COOKIE_NAME,
    SESSION_TTL_HOURS,
    create_session,
    delete_session,
    require_user,
    verify_password,
)

router = APIRouter(prefix="/api/auth", tags=["Auth"])


@router.get("/options", response_model=LoginOptionsOut)
def login_options(conn=Depends(get_db)):
    """Return selectable instructors and students for the login page dropdowns."""
    instructors = conn.execute(
        """
        SELECT id, email, full_name
        FROM users
        WHERE role = 'instructor'
        ORDER BY full_name COLLATE NOCASE, id
        """
    ).fetchall()

    students = conn.execute(
        """
        SELECT s.id, s.student_code, u.full_name, u.email
        FROM students s
        JOIN users u ON u.id = s.user_id
        ORDER BY u.full_name COLLATE NOCASE, s.id
        """
    ).fetchall()

    return {
        "instructors": [dict(row) for row in instructors],
        "students": [dict(row) for row in students],
    }


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, response: Response, conn=Depends(get_db)):
    """Verify email + password, create a server-side session, set HttpOnly cookie."""
    email = payload.email.strip().lower()
    row = conn.execute(
        """
        SELECT u.id, u.email, u.password_hash, u.full_name, u.phone, u.role,
               st.id AS student_id
        FROM users u
        LEFT JOIN students st ON st.user_id = u.id
        WHERE u.email = ?
        """,
        (email,),
    ).fetchone()
    if row is None or not verify_password(payload.password, row["password_hash"]):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    session_id, expires_at = create_session(conn, row["id"])
    response.set_cookie(
        key=SESSION_COOKIE_NAME,
        value=session_id,
        max_age=SESSION_TTL_HOURS * 3600,
        httponly=True,
        secure=COOKIE_SECURE,
        samesite="lax",
        path="/",
    )
    return {
        "expires_at": expires_at,
        "user": {
            "id": row["id"],
            "email": row["email"],
            "full_name": row["full_name"],
            "phone": row["phone"],
            "role": row["role"],
            "student_id": row["student_id"],
        },
    }


@router.post("/logout", response_model=MessageOut)
def logout(
    response: Response,
    conn=Depends(get_db),
    session_id: str | None = Cookie(default=None, alias=SESSION_COOKIE_NAME),
    user: dict = Depends(require_user),
):
    """Invalidate the server-side session and clear the session cookie."""
    if session_id:
        delete_session(conn, session_id)
    response.delete_cookie(
        key=SESSION_COOKIE_NAME,
        path="/",
        samesite="lax",
        httponly=True,
        secure=COOKIE_SECURE,
    )
    return {"detail": "Logged out."}


@router.get("/me", response_model=UserOut)
def me(user: dict = Depends(require_user)):
    """Return the account associated with the current server-side session."""
    return user
