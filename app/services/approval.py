"""Business logic for turning a pending registration into a student account.

This module has no FastAPI imports. The caller supplies a SQLModel session;
this function owns the single transaction and commits (or rolls back) it.
"""
import secrets
from datetime import datetime, timezone

from sqlmodel import Session

from app.config import settings
from app.models.aca import Department, Student, StudentStatus
from app.models.registration import Registration, RegistrationStatus
from app.models.users import Role, User
from app.security import hash_password
from app.services.placement import (
    get_or_create_batch,
    mentor_for_group,
    pick_mentor_group,
    pick_section,
)
from app.services.roll_number import next_roll_number


def approve_registration(
    session: Session,
    registration: Registration,
    hod_user: User,
) -> dict:
    """Approve one registration and return the details for the result page.

    Raises ValueError if the application is no longer pending or if the HOD
    belongs to a different department. Any database error rolls the whole
    approval back, so no half-created student is left behind.
    """
    if registration.status != RegistrationStatus.pending:
        raise ValueError("Only pending registrations can be approved.")

    hod_role = getattr(hod_user, "role", None)
    if hod_role is not None:
        role_value = hod_role.value if hasattr(hod_role, "value") else str(hod_role)
        if role_value != Role.hod.value:
            raise ValueError("Only a HOD can approve registrations.")

    if hod_user.department_id != registration.department_id:
        raise ValueError("This registration belongs to another department.")

    department = session.get(Department, registration.department_id)
    if department is None:
        raise ValueError("The selected branch no longer exists.")

    try:
        batch = get_or_create_batch(session, department, settings.ADMISSION_YEAR)
        section = pick_section(session, batch)
        group = pick_mentor_group(session, section)
        mentor = mentor_for_group(session, group)

        roll_number = next_roll_number(
            session, department, settings.ADMISSION_YEAR
        )
        temporary_password = secrets.token_urlsafe(6)  # 8 characters

        student_user = User(
            username=roll_number,
            full_name=registration.full_name,
            email=registration.email,
            password_hash=hash_password(temporary_password),
            role=Role.student,
            department_id=department.id,
            is_active=True,
            must_change_password=True,
        )
        session.add(student_user)
        session.flush()

        student = Student(
            user_id=student_user.id,
            roll_number=roll_number,
            full_name=registration.full_name,
            dob=registration.dob,
            gender=registration.gender,
            phone=registration.phone,
            email=registration.email,
            parent_name=registration.parent_name,
            department_id=department.id,
            batch_id=batch.id,
            section_id=section.id,
            mentor_group_id=group.id if group is not None else None,
            quota=registration.quota,
            admission_year=settings.ADMISSION_YEAR,
            status=StudentStatus.active,
        )
        session.add(student)
        session.flush()

        registration.status = RegistrationStatus.approved
        registration.student_id = student.id
        registration.decided_at = datetime.now(timezone.utc)
        registration.decided_by_user_id = hod_user.id
        registration.hod_remarks = None
        session.add(registration)
        session.flush()

        result = {
            "registration": registration,
            "student": student,
            "student_user": student_user,
            "department": department,
            "section": section,
            "mentor_group": group,
            "mentor": mentor,
            "roll_number": roll_number,
            "temporary_password": temporary_password,
            "section_name": section.name,
            "mentor_group_name": group.name if group is not None else None,
            "mentor_name": mentor.full_name if mentor is not None else None,
            "warning": (
                None
                if group is not None
                else "Create a new mentor group for this section."
            ),
            "admission_year": settings.ADMISSION_YEAR,
            "year_part": f"{settings.ADMISSION_YEAR % 100:02d}",
            "branch_code": department.code.upper(),
            "serial_part": roll_number[-3:],
        }

        session.commit()
    except Exception:
        session.rollback()
        raise

    return result
