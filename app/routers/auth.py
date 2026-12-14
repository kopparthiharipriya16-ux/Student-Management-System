
from pathlib import Path

from fastapi import APIRouter, Depends, Form, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import or_
from sqlmodel import Session, select

from app.config import settings
from app.database import get_session
from app.deps import get_current_user
from app.models.users import User
from app.security import (
    create_access_token,
    hash_password,
    verify_password,
)


router = APIRouter(tags=["Authentication"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(
    directory=str(BASE_DIR / "app" / "templates")
)


ROLE_DASHBOARDS = {
    "management": "/management",
    "hod": "/hod",
    "mentor": "/mentor",
    "trainer": "/trainer",
    "student": "/student",
}


def get_role_value(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


def dashboard_for(user: User) -> str:
    role = get_role_value(user)
    return ROLE_DASHBOARDS.get(role, "/login")


@router.get("/login")
def login_page(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"error": None},
    )


@router.post("/login")
def login(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    session: Session = Depends(get_session),
):
    login_value = username.strip()

    statement = select(User).where(
        or_(
            User.username == login_value,
            User.email == login_value,
        )
    )

    user = session.exec(statement).first()

    if (
        user is None
        or not user.is_active
        or not verify_password(password, user.password_hash)
    ):
        return templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"error": "Wrong username or password"},
            status_code=401,
        )

    if user.must_change_password:
        destination = "/change-password"
    else:
        destination = dashboard_for(user)

    response = RedirectResponse(
        url=destination,
        status_code=303,
    )

    token = create_access_token(
        user_id=user.id,
        role=get_role_value(user),
    )

    response.set_cookie(
        key="access_token",
        value=token,
        httponly=True,
        samesite="lax",
        secure=False,  # Set True when the site uses HTTPS.
        max_age=settings.ACCESS_TOKEN_MINUTES * 60,
        path="/",
    )

    return response


@router.get("/change-password")
def change_password_page(
    request: Request,
    user: User = Depends(get_current_user),
):
    return templates.TemplateResponse(
        request=request,
        name="change_password.html",
        context={"error": None},
    )


@router.post("/change-password")
def change_password(
    request: Request,
    new_password: str = Form(...),
    confirm_password: str = Form(...),
    user: User = Depends(get_current_user),
    session: Session = Depends(get_session),
):
    if len(new_password) < 8:
        error = "Password must contain at least 8 characters."
    elif len(new_password.encode("utf-8")) > 72:
        # bcrypt only hashes the first 72 bytes; fail clearly instead of 500ing.
        error = "Password must be at most 72 bytes."
    elif new_password != confirm_password:
        error = "The passwords do not match."
    else:
        error = None

    if error:
        return templates.TemplateResponse(
            request=request,
            name="change_password.html",
            context={"error": error},
            status_code=400,
        )

    user.password_hash = hash_password(new_password)
    user.must_change_password = False

    session.add(user)
    session.commit()

    return RedirectResponse(
        url=dashboard_for(user),
        status_code=303,
    )


@router.get("/logout")
def logout():
    response = RedirectResponse(
        url="/login",
        status_code=303,
    )
    response.delete_cookie(
        key="access_token",
        path="/",
    )
    return response
