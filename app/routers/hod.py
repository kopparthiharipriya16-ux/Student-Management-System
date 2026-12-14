"""HOD-only registration approval screens."""
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlmodel import Session, select

from app.config import settings
from app.database import get_session
from app.deps import require_role
from app.models.aca import Batch, Department, MentorGroup, Section, Student
from app.models.registration import Registration, RegistrationStatus
from app.models.users import Role, User
from app.services.approval import approve_registration

router = APIRouter(prefix="/hod", tags=["HOD approvals"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

templates.env.globals["document_count"] = lambda registration: sum(
    1
    for path in (
        registration.photo_path,
        registration.marks_memo_path,
        registration.id_proof_path,
    )
    if path
)

FILTERS = (
    ("all", "All"),
    ("pending", "Pending"),
    ("approved", "Approved"),
    ("correction", "Sent back"),
    ("rejected", "Rejected"),
)


def pending_count(session: Session, department_id: int | None) -> int:
    if department_id is None:
        return 0
    return (
        session.exec(
            select(func.count(Registration.id)).where(
                Registration.department_id == department_id,
                Registration.status == RegistrationStatus.pending,
            )
        ).one()
        or 0
    )


def context(
    request: Request,
    user: User,
    session: Session,
    active: str,
    **extra,
) -> dict:
    role = user.role.value if hasattr(user.role, "value") else str(user.role)
    pending = pending_count(session, user.department_id)
    menu = [
        {"label": "Dashboard", "url": "/hod", "active": active == "dashboard"},
        {
            "label": "Registrations",
            "url": "/hod/registrations",
            "active": active == "registrations",
            "badge": pending or None,
        },
        {"label": "Students", "disabled": True, "note": "Day 2"},
        {"label": "Mentor groups", "disabled": True, "note": "Day 2"},
        {"label": "Subjects", "disabled": True, "note": "Day 3"},
        {"label": "Leave requests", "disabled": True, "note": "Day 3"},
    ]
    values = {
        "menu_links": menu,
        "current_user": {"full_name": user.full_name, "role": role},
        "pending_count": pending,
    }
    values.update(extra)
    return values


def render(request: Request, name: str, values: dict, status_code: int = 200):
    return templates.TemplateResponse(
        request=request,
        name=name,
        context=values,
        status_code=status_code,
    )


def own_registration(
    session: Session, registration_id: int, user: User
) -> Registration:
    registration = session.get(Registration, registration_id)
    if registration is None or registration.department_id != user.department_id:
        raise HTTPException(status_code=404, detail="Registration not found")
    return registration


def notice(
    request: Request,
    user: User,
    session: Session,
    title: str,
    message: str,
):
    return render(
        request,
        "hod/notice.html",
        context(request, user, session, "registrations", title=title, message=message),
    )


@router.get("")
def hod_home(
    request: Request,
    user: User = Depends(require_role(Role.hod)),
    session: Session = Depends(get_session),
):
    department_id = user.department_id
    student_count = (
        session.exec(
            select(func.count(Student.id)).where(
                Student.department_id == department_id
            )
        ).one()
        or 0
    )

    batches = session.exec(
        select(Batch).where(Batch.department_id == department_id)
    ).all()
    batch_ids = [batch.id for batch in batches]
    batch_years = {batch.id: batch.start_year for batch in batches}

    sections = (
        session.exec(
            select(Section).where(Section.batch_id.in_(batch_ids))
        ).all()
        if batch_ids
        else []
    )
    section_ids = [section.id for section in sections]
    groups = (
        session.exec(
            select(MentorGroup).where(MentorGroup.section_id.in_(section_ids))
        ).all()
        if section_ids
        else []
    )
    group_by_section = {group.section_id: group for group in groups}

    section_rows = []
    unassigned_sections = []
    for section in sections:
        count = (
            session.exec(
                select(func.count(Student.id)).where(
                    Student.section_id == section.id
                )
            ).one()
            or 0
        )
        group = group_by_section.get(section.id)
        mentor = session.get(User, group.mentor_user_id) if group else None
        row = {
            "batch_year": batch_years.get(section.batch_id),
            "name": section.name,
            "year": section.current_year,
            "semester": section.current_semester,
            "students": count,
            "mentor": mentor.full_name if mentor else "Not assigned",
            "group": group.name if group else None,
        }
        section_rows.append(row)
        if count and group is None:
            unassigned_sections.append(row)

    section_rows.sort(key=lambda row: (row["batch_year"] or 0, row["name"]), reverse=True)

    return render(
        request,
        "hod/dashboard.html",
        context(
            request,
            user,
            session,
            "dashboard",
            student_count=student_count,
            section_count=len(sections),
            mentor_group_count=len(groups),
            pending_count=pending_count(session, department_id),
            section_rows=section_rows,
            unassigned_sections=unassigned_sections,
        ),
    )


@router.get("/registrations")
def registrations(
    request: Request,
    status: str = "all",
    user: User = Depends(require_role(Role.hod)),
    session: Session = Depends(get_session),
):
    statement = select(Registration).where(
        Registration.department_id == user.department_id
    )
    if status in {key for key, _ in FILTERS} and status != "all":
        statement = statement.where(Registration.status == status)
    registrations = session.exec(
        statement.order_by(Registration.submitted_at.desc())
    ).all()

    year = settings.ADMISSION_YEAR
    year_start = datetime(year, 1, 1, tzinfo=timezone.utc)
    year_end = datetime(year + 1, 1, 1, tzinfo=timezone.utc)

    def count(filter_status: RegistrationStatus, this_year: bool = False) -> int:
        clause = select(func.count(Registration.id)).where(
            Registration.department_id == user.department_id,
            Registration.status == filter_status,
        )
        if this_year:
            clause = clause.where(
                Registration.submitted_at >= year_start,
                Registration.submitted_at < year_end,
            )
        return session.exec(clause).one() or 0

    department = session.get(Department, user.department_id)
    kpis = {
        "pending": count(RegistrationStatus.pending),
        "approved": count(RegistrationStatus.approved, this_year=True),
        "correction": count(RegistrationStatus.correction),
        "rejected": count(RegistrationStatus.rejected),
        "intake": department.intake if department else 0,
    }

    return render(
        request,
        "hod/registrations.html",
        context(
            request,
            user,
            session,
            "registrations",
            registrations=registrations,
            filters=FILTERS,
            active_status=status,
            kpis=kpis,
        ),
    )


@router.get("/registrations/{registration_id}")
def registration_detail(
    request: Request,
    registration_id: int,
    user: User = Depends(require_role(Role.hod)),
    session: Session = Depends(get_session),
):
    registration = own_registration(session, registration_id, user)
    department = session.get(Department, registration.department_id)
    return render(
        request,
        "hod/detail.html",
        context(
            request,
            user,
            session,
            "registrations",
            registration=registration,
            department=department,
            error=None,
        ),
    )


@router.post("/registrations/{registration_id}/approve")
def approve(
    request: Request,
    registration_id: int,
    user: User = Depends(require_role(Role.hod)),
    session: Session = Depends(get_session),
):
    registration = own_registration(session, registration_id, user)
    if registration.status != RegistrationStatus.pending:
        return notice(
            request,
            user,
            session,
            "No action needed",
            "This application has already been decided and cannot be approved again.",
        )

    try:
        result = approve_registration(session, registration, user)
    except ValueError as error:
        session.rollback()
        return notice(request, user, session, "Could not approve", str(error))
    except Exception:
        session.rollback()
        raise

    return render(
        request,
        "hod/result.html",
        context(request, user, session, "registrations", **result),
    )


@router.post("/registrations/{registration_id}/reject")
def reject(
    request: Request,
    registration_id: int,
    remarks: str = Form(""),
    user: User = Depends(require_role(Role.hod)),
    session: Session = Depends(get_session),
):
    registration = own_registration(session, registration_id, user)
    if registration.status != RegistrationStatus.pending:
        return notice(
            request,
            user,
            session,
            "No action needed",
            "This application has already been decided.",
        )

    remarks = remarks.strip()
    if not remarks:
        return render(
            request,
            "hod/detail.html",
            context(
                request,
                user,
                session,
                "registrations",
                registration=registration,
                department=session.get(Department, registration.department_id),
                error="Remarks are required to reject an application.",
            ),
            status_code=400,
        )

    registration.status = RegistrationStatus.rejected
    registration.hod_remarks = remarks
    registration.decided_at = datetime.now(timezone.utc)
    registration.decided_by_user_id = user.id
    session.add(registration)
    session.commit()

    return notice(
        request,
        user,
        session,
        "Application rejected",
        f"{registration.full_name}'s application was rejected with remarks: {remarks}",
    )


@router.post("/registrations/{registration_id}/correction")
def correction(
    request: Request,
    registration_id: int,
    remarks: str = Form(""),
    user: User = Depends(require_role(Role.hod)),
    session: Session = Depends(get_session),
):
    registration = own_registration(session, registration_id, user)
    if registration.status != RegistrationStatus.pending:
        return notice(
            request,
            user,
            session,
            "No action needed",
            "This application has already been decided.",
        )

    remarks = remarks.strip()
    if not remarks:
        return render(
            request,
            "hod/detail.html",
            context(
                request,
                user,
                session,
                "registrations",
                registration=registration,
                department=session.get(Department, registration.department_id),
                error="Remarks are required to send an application back.",
            ),
            status_code=400,
        )

    registration.status = RegistrationStatus.correction
    registration.hod_remarks = remarks
    registration.decided_at = datetime.now(timezone.utc)
    registration.decided_by_user_id = user.id
    session.add(registration)
    session.commit()

    return notice(
        request,
        user,
        session,
        "Sent back for correction",
        f"{registration.full_name}'s application was sent back with remarks: {remarks}",
    )
