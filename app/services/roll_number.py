"""Roll number allocation for a department and admission year.

This module intentionally contains no FastAPI code: it only needs a SQLModel
session and plain model objects, so it can be tested on its own.
"""
from sqlmodel import Session, select

from app.models.aca import Department, RollCounter


def next_roll_number(
    session: Session,
    department: Department,
    admission_year: int,
) -> str:
    """Return the next roll number for this branch and year.

    A counter table is safer than counting students: students can be deleted,
    transferred to another branch or imported with older roll numbers, so a
    COUNT could reuse a serial that is already in use. Updating one counter
    row also gives concurrent approvals a single, ordered source of serials.
    """
    counter = session.exec(
        select(RollCounter).where(
            RollCounter.department_id == department.id,
            RollCounter.admission_year == admission_year,
        )
    ).first()

    if counter is None:
        counter = RollCounter(
            department_id=department.id,
            admission_year=admission_year,
            last_serial=0,
        )
        session.add(counter)
        session.flush()

    counter.last_serial += 1
    session.add(counter)
    session.flush()

    return (
        f"{admission_year % 100:02d}"
        f"{department.code.upper()}"
        f"{counter.last_serial:03d}"
    )
