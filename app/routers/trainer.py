"""External trainer dashboard: teaching assignments."""
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlmodel import Session, select

from app.database import get_session
from app.deps import require_role
from app.models.aca import Section, Student, Subject, TeachingAssignment
from app.models.users import Role, User

router = APIRouter(prefix="/trainer", tags=["External Trainer"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


@router.get("")
def trainer_home(
    request: Request,
    user: User = Depends(require_role(Role.trainer)),
    session: Session = Depends(get_session),
):
    role = user.role.value if hasattr(user.role, "value") else str(user.role)

    assignments = session.exec(
        select(TeachingAssignment).where(
            TeachingAssignment.teacher_user_id == user.id
        )
    ).all()

    rows = []
    for assignment in assignments:
        subject = session.get(Subject, assignment.subject_id)
        section = session.get(Section, assignment.section_id)
        count = (
            session.exec(
                select(func.count(Student.id)).where(
                    Student.section_id == assignment.section_id
                )
            ).one()
            or 0
        )
        rows.append(
            {
                "subject": subject.name if subject else "Unknown subject",
                "code": subject.code if subject else "",
                "section": section.name if section else "Not assigned",
                "students": count,
            }
        )

    rows.sort(key=lambda row: (row["section"], row["subject"]))

    return templates.TemplateResponse(
        request=request,
        name="trainer/dashboard.html",
        context={
            "menu_links": [
                {"label": "Dashboard", "url": "/trainer", "active": True},
                {"label": "Teaching assignments", "disabled": True, "note": "Day 2"},
                {"label": "Marks", "disabled": True, "note": "Day 3"},
            ],
            "current_user": {"full_name": user.full_name, "role": role},
            "assignments": rows,
        },
    )
