"""Quick tests for the approval services using an in-memory SQLite database.

Run with `python tests/test_services.py` from the project root, or with pytest
if it is installed. No HTTP/server is involved.
"""
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, Session, create_engine, select

from app.models.aca import (
    Department,
    MentorGroup,
    RollCounter,
    Student,
)
from app.models.registration import Registration, RegistrationStatus
from app.models.users import Role, User
from app.services.approval import approve_registration
from app.services.placement import (
    get_or_create_batch,
    pick_mentor_group,
    pick_section,
)
from app.services.roll_number import next_roll_number

YEAR = 2026


def memory_session() -> Session:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def make_department(session: Session, code: str = "CSE") -> Department:
    department = Department(code=code, name=f"{code} Department", intake=120)
    session.add(department)
    session.flush()
    return department


def make_user(
    session: Session,
    username: str,
    role: Role,
    department_id: int,
    full_name: str = "Test User",
) -> User:
    user = User(
        username=username,
        full_name=full_name,
        email=f"{username}@college.edu",
        password_hash="not-a-real-hash",
        role=role,
        department_id=department_id,
        is_active=True,
        must_change_password=False,
    )
    session.add(user)
    session.flush()
    return user


def test_roll_numbers_go_001_002_003():
    with memory_session() as session:
        department = make_department(session)

        numbers = [
            next_roll_number(session, department, YEAR) for _ in range(3)
        ]
        assert numbers == ["26CSE001", "26CSE002", "26CSE003"]

        counter = session.exec(
            select(RollCounter).where(
                RollCounter.department_id == department.id,
                RollCounter.admission_year == YEAR,
            )
        ).one()
        assert counter.last_serial == 3


def test_full_mentor_group_is_skipped():
    with memory_session() as session:
        department = make_department(session)
        batch = get_or_create_batch(session, department, YEAR)
        section = pick_section(session, batch)
        mentor = make_user(
            session, "mentor.cse", Role.mentor, department.id, "CSE Mentor"
        )

        full_group = MentorGroup(
            section_id=section.id,
            name="G1",
            mentor_user_id=mentor.id,
            capacity=30,
        )
        open_group = MentorGroup(
            section_id=section.id,
            name="G2",
            mentor_user_id=mentor.id,
            capacity=30,
        )
        session.add_all([full_group, open_group])
        session.flush()

        for index in range(30):
            user = make_user(
                session, f"student{index}", Role.student, department.id
            )
            session.add(
                Student(
                    user_id=user.id,
                    roll_number=f"26CSE{index:03d}",
                    full_name=f"Student {index}",
                    dob=date(2008, 1, 1),
                    gender="Other",
                    phone="9876543210",
                    email=f"student{index}@example.com",
                    parent_name="Parent",
                    department_id=department.id,
                    batch_id=batch.id,
                    section_id=section.id,
                    mentor_group_id=full_group.id,
                    quota="General",
                    admission_year=YEAR,
                )
            )
        session.commit()

        assert pick_mentor_group(session, section).id == open_group.id


def test_second_approve_call_fails():
    with memory_session() as session:
        department = make_department(session)
        hod = make_user(
            session, "hod.cse", Role.hod, department.id, "CSE HOD"
        )
        registration = Registration(
            reference_no="REG-2026-00001",
            full_name="Asha Rao",
            dob=date(2008, 5, 12),
            gender="Female",
            phone="9876543210",
            email="asha@example.com",
            parent_name="Suresh Rao",
            department_id=department.id,
            quota="General",
            tenth_percent=88.5,
            inter_percent=91.2,
            photo_path="/photo.png",
            marks_memo_path="/memo.pdf",
            id_proof_path="/id.jpg",
            status=RegistrationStatus.pending,
        )
        session.add(registration)
        session.commit()

        result = approve_registration(session, registration, hod)
        assert result["roll_number"] == "26CSE001"
        assert len(result["temporary_password"]) == 8
        assert result["section_name"] == "A"
        assert result["mentor_group_name"] is None
        assert result["warning"] == "Create a new mentor group for this section."

        try:
            approve_registration(session, registration, hod)
        except ValueError as error:
            assert "pending" in str(error)
        else:
            raise AssertionError("A second approval should fail")

        other_department = make_department(session, "ECE")
        other_hod = make_user(
            session, "hod.ece", Role.hod, other_department.id, "ECE HOD"
        )
        other_registration = Registration(
            reference_no="REG-2026-00002",
            full_name="Ravi Kumar",
            dob=date(2008, 8, 20),
            gender="Male",
            phone="9123456789",
            email="ravi@example.com",
            parent_name="Kumar",
            department_id=department.id,
            quota="OBC",
            tenth_percent=76,
            inter_percent=82,
            photo_path="/photo.png",
            marks_memo_path="/memo.pdf",
            id_proof_path="/id.jpg",
            status=RegistrationStatus.pending,
        )
        session.add(other_registration)
        session.commit()

        try:
            approve_registration(session, other_registration, other_hod)
        except ValueError as error:
            assert "another department" in str(error)
        else:
            raise AssertionError("Another department's HOD must not approve")

        assert len(session.exec(select(Student)).all()) == 1
        assert registration.status == RegistrationStatus.approved


def main() -> None:
    tests = (
        test_roll_numbers_go_001_002_003,
        test_full_mentor_group_is_skipped,
        test_second_approve_call_fails,
    )
    for test in tests:
        test()
        print(f"PASS {test.__name__}")
    print(f"{len(tests)} tests passed")


if __name__ == "__main__":
    main()
