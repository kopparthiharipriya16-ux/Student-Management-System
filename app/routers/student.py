"""Student dashboard and read-only attendance view."""
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlmodel import Session, select

from app.database import get_session
from app.deps import require_role
from app.models.aca import Batch, Department, MentorGroup, Section, Student
from app.models.later import Notice, NoticeAudience
from app.models.users import Role, User
from app.services.attendance import attendance_summary, day_detail

router = APIRouter(prefix="/student", tags=["Student"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def role_value(user: User) -> str:
    return user.role.value if hasattr(user.role, "value") else str(user.role)


def menu(active: str) -> list[dict]:
    return [
        {"label": "Dashboard", "url": "/student", "active": active == "dashboard"},
        {"label": "My details", "disabled": True, "note": "Day 2"},
        {
            "label": "Attendance",
            "url": "/student/attendance",
            "active": active == "attendance",
        },
        {"label": "Marks", "disabled": True, "note": "Day 3"},
        {"label": "Leave requests", "disabled": True, "note": "Day 3"},
    ]


def own_student(session: Session, user: User) -> Student | None:
    return session.exec(
        select(Student).where(Student.user_id == user.id)
    ).first()


def not_allowed(request: Request, user: User):
    return templates.TemplateResponse(
        request=request,
        name="not_allowed.html",
        context={
            "current_user": {
                "full_name": user.full_name,
                "role": role_value(user),
            }
        },
        status_code=403,
    )


def latest_notice(session: Session, student: Student) -> Notice | None:
    """Newest notice meant for this student, or None."""
    notices = session.exec(select(Notice).order_by(Notice.created_at.desc())).all()
    for notice in notices:
        if notice.audience == NoticeAudience.all:
            return notice
        if (
            notice.audience == NoticeAudience.department
            and notice.department_id == student.department_id
        ):
            return notice
        if (
            notice.audience == NoticeAudience.section
            and notice.section_id == student.section_id
        ):
            return notice
        if notice.audience == NoticeAudience.role and notice.role == Role.student:
            return notice
    return None


@router.get("")
def student_home(
    request: Request,
    user: User = Depends(require_role(Role.student)),
    session: Session = Depends(get_session),
):
    role = role_value(user)
    student = own_student(session, user)

    if student is None:
        return templates.TemplateResponse(
            request=request,
            name="student/dashboard.html",
            context={
                "menu_links": menu("dashboard"),
                "current_user": {"full_name": user.full_name, "role": role},
                "student": None,
            },
        )

    department = session.get(Department, student.department_id)
    batch = session.get(Batch, student.batch_id)
    section = session.get(Section, student.section_id)
    group = (
        session.get(MentorGroup, student.mentor_group_id)
        if student.mentor_group_id
        else None
    )
    mentor = session.get(User, group.mentor_user_id) if group else None
    notice = latest_notice(session, student)
    attendance = attendance_summary(session, student)

    status = (
        student.status.value
        if hasattr(student.status, "value")
        else str(student.status)
    )

    return templates.TemplateResponse(
        request=request,
        name="student/dashboard.html",
        context={
            "menu_links": menu("dashboard"),
            "current_user": {"full_name": user.full_name, "role": role},
            "student": student,
            "first_name": student.full_name.split()[0],
            "department": department,
            "batch": batch,
            "section": section,
            "group": group,
            "mentor": mentor,
            "notice": notice,
            "status": status,
            "attendance": attendance,
        },
    )


@router.get("/attendance")
def attendance_page(
    request: Request,
    day: str | None = None,
    student_id: int | None = None,
    user: User = Depends(require_role(Role.student)),
    session: Session = Depends(get_session),
):
    student = own_student(session, user)
    if student is None:
        return not_allowed(request, user)
    if student_id is not None and student_id != student.id:
        return not_allowed(request, user)

    summary = attendance_summary(session, student)
    selected_day = None
    selected_date = None
    error = None

    if day:
        try:
            selected_date = date.fromisoformat(day)
        except ValueError:
            error = "That date could not be read."
        else:
            selected_day = day_detail(session, student, selected_date)

    return templates.TemplateResponse(
        request=request,
        name="student/attendance.html",
        context={
            "menu_links": menu("attendance"),
            "current_user": {
                "full_name": user.full_name,
                "role": role_value(user),
            },
            "student": student,
            "summary": summary,
            "selected_day": selected_day,
            "selected_date": selected_date,
            "error": error,
        },
    )


@router.get("/attendance/{other_student_id}")
def attendance_for_other_student(
    request: Request,
    other_student_id: int,
    user: User = Depends(require_role(Role.student)),
    session: Session = Depends(get_session),
):
    """A guessed student id in the URL must never expose someone's data."""
    student = own_student(session, user)
    if student is None or other_student_id != student.id:
        return not_allowed(request, user)
    return RedirectResponse(url="/student/attendance", status_code=303)
