
from datetime import date, datetime, timezone
from enum import Enum
from typing import Optional

from sqlmodel import SQLModel, Field


class RegistrationStatus(str, Enum):
    pending = "pending"
    approved = "approved"
    rejected = "rejected"
    correction = "correction"


class Registration(SQLModel, table=True):
    __tablename__ = "registration"

    id: Optional[int] = Field(default=None, primary_key=True)

    reference_no: str = Field(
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

    quota: str = Field(max_length=30)
    entrance_rank: Optional[int] = Field(default=None)

    tenth_percent: float
    inter_percent: float

    photo_path: str
    marks_memo_path: str
    id_proof_path: str

    status: RegistrationStatus = Field(
        default=RegistrationStatus.pending
    )

    hod_remarks: Optional[str] = Field(default=None)

    submitted_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc)
    )
    decided_at: Optional[datetime] = Field(default=None)

    decided_by_user_id: Optional[int] = Field(
        default=None,
        foreign_key="user.id"
    )

    student_id: Optional[int] = Field(
        default=None,
        foreign_key="student.id"
    )
