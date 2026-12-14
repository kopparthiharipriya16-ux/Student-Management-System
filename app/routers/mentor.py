"""Mentor dashboard: the mentor's group and its students."""
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlmodel import Session, select

from app.database import get_session
from app.deps import require_role
from app.models.aca import Batch, MentorGroup, Section, Student
from app.models.users import Role, User

router = APIRouter(prefix="/mentor", tags=["Mentor"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


def context(user: User, active: str = "dashboard") -> dict:
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    return {
        "menu_links": [
            {"label": "Dashboard", "url": "/mentor", "active": active == "dashboard"},
            {"label": "My group", "disabled": True, "note": "Day 2"},
            {"label": "Attendance", "disabled": True, "note": "Day 2"},
            {"label": "Leave requests", "disabled": True, "note": "Day 3"},
        ],
        "current_user": {"full_name": user.full_name, "role": role},
    }


@router.get("")
def mentor_home(
    request: Request,
    user: User = Depends(require_role(Role.mentor)),
    session: Session = Depends(get_session),
):
    groups = session.exec(
        select(MentorGroup).where(MentorGroup.mentor_user_id == user.id)
    ).all()

    group_rows = []
    student_rows = []
    for group in groups:
        section = session.get(Section, group.section_id)
        batch = session.get(Batch, section.batch_id) if section else None
        count = (
            session.exec(
                select(func.count(Student.id)).where(
                    Student.mentor_group_id == group.id
                )
            ).one()
            or 0
        )
        group_rows.append(
            {
                "name": group.name,
                "section": section.name if section else "Not assigned",
                "batch_year": batch.start_year if batch else None,
                "count": count,
                "capacity": group.capacity,
            }
        )

        students = session.exec(
            select(Student)
            .where(Student.mentor_group_id == group.id)
            .order_by(Student.roll_number)
        ).all()
        for student in students:
            student_rows.append(
                {
                    "roll_number": student.roll_number,
                    "name": student.full_name,
                    "phone": student.phone,
                    "group": group.name,
                }
            )

    values = context(user)
    values.update(
        group_rows=group_rows,
        student_rows=student_rows,
        total_students=len(student_rows),
    )
    return templates.TemplateResponse(
        request=request,
        name="mentor/dashboard.html",
        context=values,
    )
