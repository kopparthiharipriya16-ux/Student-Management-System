"""Batch, section and mentor group placement helpers.

Plain SQLModel functions only — no HTTP or FastAPI imports.
"""
from sqlalchemy import func
from sqlmodel import Session, select

from app.models.aca import (
    Batch,
    Department,
    MentorGroup,
    Section,
    Student,
)
from app.models.users import User

MENTOR_GROUP_SIZE = 30


def get_or_create_batch(
    session: Session,
    department: Department,
    admission_year: int,
) -> Batch:
    """Return this branch's batch for the year, creating it if needed."""
    batch = session.exec(
        select(Batch).where(
            Batch.department_id == department.id,
            Batch.start_year == admission_year,
        )
    ).first()

    if batch is None:
        batch = Batch(
            department_id=department.id,
            start_year=admission_year,
            end_year=admission_year + 4,
        )
        session.add(batch)
        session.flush()

    return batch


def _next_section_name(sections: list[Section]) -> str:
    """Pick the first unused name in A, B, C, ... sequence."""
    existing = {section.name for section in sections}
    index = 0
    while True:
        name = chr(ord("A") + index)
        if name not in existing:
            return name
        index += 1


def pick_section(session: Session, batch: Batch) -> Section:
    """Return the least-full section with space, or create the next one."""
    sections = session.exec(
        select(Section).where(Section.batch_id == batch.id).order_by(Section.name)
    ).all()

    best: Section | None = None
    best_count = 0
    for section in sections:
        count = session.exec(
            select(func.count(Student.id)).where(Student.section_id == section.id)
        ).one() or 0
        if count < section.capacity and (best is None or count < best_count):
            best, best_count = section, count

    if best is not None:
        return best

    section = Section(
        batch_id=batch.id,
        name=_next_section_name(sections),
        current_year=1,
        current_semester=1,
        capacity=60,
    )
    session.add(section)
    session.flush()
    return section


def pick_mentor_group(session: Session, section: Section) -> MentorGroup | None:
    """Return the least-full group with space, or None when all are full."""
    groups = session.exec(
        select(MentorGroup).where(MentorGroup.section_id == section.id)
    ).all()

    best: MentorGroup | None = None
    best_count = 0
    for group in groups:
        count = session.exec(
            select(func.count(Student.id)).where(
                Student.mentor_group_id == group.id
            )
        ).one() or 0
        if count < MENTOR_GROUP_SIZE and (best is None or count < best_count):
            best, best_count = group, count

    return best


def mentor_for_group(session: Session, group: MentorGroup | None) -> User | None:
    """Look up the mentor for a group, if it has one."""
    if group is None:
        return None
    return session.get(User, group.mentor_user_id)
