
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import CheckConstraint, UniqueConstraint
from sqlmodel import SQLModel, Field, Relationship

from app.models.users import User


class StudentStatus(str, Enum):
    active = "active"
    detained = "detained"
    graduated = "graduated"
    dropped = "dropped"


class Department(SQLModel, table=True):
    __tablename__ = "department"

    id: Optional[int] = Field(default=None, primary_key=True)
    code: str = Field(unique=True, index=True, max_length=10)
    name: str = Field(max_length=100)
    intake: int = Field(default=120)

    hod_user_id: Optional[int] = Field(
        default=None,
        foreign_key="user.id"
    )


class Batch(SQLModel, table=True):
    __tablename__ = "batch"

    __table_args__ = (
        CheckConstraint(
            "end_year = start_year + 4",
            name="check_batch_four_years"
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    department_id: int = Field(foreign_key="department.id")
    start_year: int
    end_year: int


class Section(SQLModel, table=True):
    __tablename__ = "section"

    __table_args__ = (
        CheckConstraint(
            "current_year >= 1 AND current_year <= 4",
            name="check_section_year"
        ),
        CheckConstraint(
            "current_semester >= 1 AND current_semester <= 8",
            name="check_section_semester"
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    batch_id: int = Field(foreign_key="batch.id")
    name: str = Field(max_length=10)

    current_year: int
    current_semester: int

    capacity: int = Field(default=60)


class MentorGroup(SQLModel, table=True):
    __tablename__ = "mentor_group"

    __table_args__ = (
        CheckConstraint(
            "capacity >= 1 AND capacity <= 30",
            name="check_mentor_group_capacity"
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    section_id: int = Field(foreign_key="section.id")
    name: str = Field(max_length=100)

    mentor_user_id: int = Field(foreign_key="user.id")
    capacity: int = Field(default=30)


class Student(SQLModel, table=True):
    __tablename__ = "student"

    id: Optional[int] = Field(default=None, primary_key=True)

    user_id: int = Field(
        foreign_key="user.id",
        unique=True
    )

    roll_number: str = Field(
        unique=True,
        index=True,
        max_length=30
    )

    full_name: str = Field(max_length=150)
    dob: date
    gender: str = Field(max_length=20)
    phone: str = Field(max_length=20)
    email: str = Field(max_length=150)
    parent_name: str = Field(max_length=150)

    department_id: int = Field(foreign_key="department.id")
    batch_id: int = Field(foreign_key="batch.id")
    section_id: int = Field(foreign_key="section.id")

    mentor_group_id: Optional[int] = Field(
        default=None,
        foreign_key="mentor_group.id"
    )

    quota: str = Field(max_length=30)
    admission_year: int

    status: StudentStatus = Field(default=StudentStatus.active)
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )

    # Relationships make it easier to access related data in templates.
    user: Optional[User] = Relationship()
    department: Optional[Department] = Relationship()
    section: Optional[Section] = Relationship()
    mentor_group: Optional[MentorGroup] = Relationship()


class Subject(SQLModel, table=True):
    __tablename__ = "subject"

    id: Optional[int] = Field(default=None, primary_key=True)

    code: str = Field(max_length=30, index=True)
    name: str = Field(max_length=150)

    department_id: int = Field(foreign_key="department.id")

    year: int
    semester: int
    credits: int


class TeachingAssignment(SQLModel, table=True):
    __tablename__ = "teaching_assignment"

    id: Optional[int] = Field(default=None, primary_key=True)

    subject_id: int = Field(foreign_key="subject.id")
    section_id: int = Field(foreign_key="section.id")
    teacher_user_id: int = Field(foreign_key="user.id")


class RollCounter(SQLModel, table=True):
    __tablename__ = "roll_counter"

    __table_args__ = (
        UniqueConstraint(
            "department_id",
            "admission_year",
            name="unique_department_admission_year"
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    department_id: int = Field(foreign_key="department.id")
    admission_year: int

    last_serial: int = Field(default=0)
