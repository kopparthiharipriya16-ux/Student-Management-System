"""Management dashboard: college-wide numbers from the database."""
from pathlib import Path

from fastapi import APIRouter, Depends, Request
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlmodel import Session, select

from app.database import get_session
from app.deps import require_role
from app.models.aca import Department, Student
from app.models.registration import Registration, RegistrationStatus
from app.models.users import Role, User

router = APIRouter(prefix="/management", tags=["Management"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))


@router.get("")
def management_home(
    request: Request,
    user: User = Depends(require_role(Role.management)),
    session: Session = Depends(get_session),
):
    role = user.role.value if hasattr(user.role, "value") else str(user.role)

    total_students = session.exec(select(func.count(Student.id))).one() or 0
    departments = session.exec(
        select(Department).order_by(Department.name)
    ).all()
    pending = (
        session.exec(
            select(func.count(Registration.id)).where(
                Registration.status == RegistrationStatus.pending
            )
        ).one()
        or 0
    )

    years = sorted(
        {student.admission_year for student in session.exec(select(Student)).all()}
    )
    students_per_year = [
        {
            "year": year,
            "count": session.exec(
                select(func.count(Student.id)).where(
                    Student.admission_year == year
                )
            ).one()
            or 0,
        }
        for year in years
    ]

    department_rows = []
    for department in departments:
        student_count = (
            session.exec(
                select(func.count(Student.id)).where(
                    Student.department_id == department.id
                )
            ).one()
            or 0
        )
        pending_count = (
            session.exec(
                select(func.count(Registration.id)).where(
                    Registration.department_id == department.id,
                    Registration.status == RegistrationStatus.pending,
                )
            ).one()
            or 0
        )
        hod = (
            session.get(User, department.hod_user_id)
            if department.hod_user_id
            else None
        )
        department_rows.append(
            {
                "code": department.code,
                "name": department.name,
                "hod": hod.full_name if hod else "Not assigned",
                "students": student_count,
                "pending": pending_count,
            }
        )

    average_per_year = round(
        sum(item["count"] for item in students_per_year) / len(students_per_year)
    ) if students_per_year else 0

    largest = max((row["students"] for row in department_rows), default=0) or 1
    for row in department_rows:
        row["percent"] = round(row["students"] * 100 / largest)

    return templates.TemplateResponse(
        request=request,
        name="management/dashboard.html",
        context={
            "menu_links": [
                {"label": "Dashboard", "url": "/management", "active": True},
                {"label": "Reports", "disabled": True, "note": "Day 2"},
                {"label": "Settings", "disabled": True, "note": "Soon"},
            ],
            "current_user": {"full_name": user.full_name, "role": role},
            "total_students": total_students,
            "department_count": len(departments),
            "pending": pending,
            "students_per_year": students_per_year,
            "average_per_year": average_per_year,
            "department_rows": department_rows,
        },
    )
