
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlalchemy import UniqueConstraint
from sqlmodel import SQLModel, Field

from app.models.users import Role


class AttendanceStatus(str, Enum):
    present = "present"
    absent = "absent"
    late = "late"


class ExamType(str, Enum):
    mid1 = "mid1"
    mid2 = "mid2"
    internal = "internal"
    semester = "semester"


class LeaveStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"


class NoticeAudience(str, Enum):
    all = "all"
    department = "department"
    section = "section"
    role = "role"


class Attendance(SQLModel, table=True):
    __tablename__ = "attendance"

    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "date",
            "period",
            name="unique_student_date_period"
        ),
    )

    id: Optional[int] = Field(default=None, primary_key=True)

    student_id: int = Field(foreign_key="student.id")
    section_id: int = Field(foreign_key="section.id")

    date: date
    period: int = Field(ge=1, le=7)

    status: AttendanceStatus

    marked_by_user_id: int = Field(foreign_key="user.id")


class Mark(SQLModel, table=True):
    __tablename__ = "mark"

    id: Optional[int] = Field(default=None, primary_key=True)

    student_id: int = Field(foreign_key="student.id")
    subject_id: int = Field(foreign_key="subject.id")

    exam_type: ExamType

    max_marks: float
    marks_obtained: float

    entered_by_user_id: int = Field(foreign_key="user.id")


class Exam(SQLModel, table=True):
    __tablename__ = "exam"

    id: Optional[int] = Field(default=None, primary_key=True)

    name: str = Field(max_length=150)

    department_id: int = Field(foreign_key="department.id")

    year: int
    semester: int

    start_date: date
    end_date: date

    is_published: bool = Field(default=False)


class ExamSchedule(SQLModel, table=True):
    __tablename__ = "exam_schedule"

    id: Optional[int] = Field(default=None, primary_key=True)

    exam_id: int = Field(foreign_key="exam.id")
    subject_id: int = Field(foreign_key="subject.id")

    exam_date: date
    session: str = Field(max_length=2)
    room: str = Field(max_length=50)


class HallTicket(SQLModel, table=True):
    __tablename__ = "hall_ticket"

    id: Optional[int] = Field(default=None, primary_key=True)

    exam_id: int = Field(foreign_key="exam.id")
    student_id: int = Field(foreign_key="student.id")

    ticket_no: str = Field(unique=True, index=True, max_length=50)

    is_eligible: bool = Field(default=True)
    reason: Optional[str] = Field(default=None)

    generated_at: datetime = Field(default_factory=datetime.utcnow)


class LeaveRequest(SQLModel, table=True):
    __tablename__ = "leave_request"

    id: Optional[int] = Field(default=None, primary_key=True)

    student_id: int = Field(foreign_key="student.id")

    from_date: date
    to_date: date

    reason: str

    status: LeaveStatus = Field(default=LeaveStatus.pending)

    decided_by_user_id: Optional[int] = Field(
        default=None,
        foreign_key="user.id"
    )


class Notice(SQLModel, table=True):
    __tablename__ = "notice"

    id: Optional[int] = Field(default=None, primary_key=True)

    title: str = Field(max_length=200)
    body: str

    audience: NoticeAudience = Field(default=NoticeAudience.all)

    department_id: Optional[int] = Field(
        default=None,
        foreign_key="department.id"
    )

    section_id: Optional[int] = Field(
        default=None,
        foreign_key="section.id"
    )

    role: Optional[Role] = Field(default=None)

    created_by_user_id: int = Field(foreign_key="user.id")

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
