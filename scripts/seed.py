"""Load deterministic demo data into a fresh database.

Run: python -m scripts.seed

WARNING: demo passwords are for demonstration only. Never use them for real
users. The command drops every table, so it can be run again at any time.
"""
import random
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlalchemy import func
from sqlmodel import Session, SQLModel, select

from app.config import settings
from app.database import engine
from app.models.aca import (
    Batch,
    Department,
    MentorGroup,
    RollCounter,
    Section,
    Student,
    StudentStatus,
    Subject,
    TeachingAssignment,
)
from app.models.later import (
    Attendance,
    AttendanceStatus,
    Exam,
    ExamSchedule,
    HallTicket,
    LeaveRequest,
    LeaveStatus,
    Mark,
    Notice,
    NoticeAudience,
)
from app.models.registration import Registration, RegistrationStatus
from app.models.users import Role, User
from app.security import hash_password
from app.services.roll_number import next_roll_number

SEED = 2026
DEMO_NOW = datetime(2026, 11, 27, 9, 0, tzinfo=timezone.utc)
YEARS = (2023, 2024, 2025, 2026)
SECTION_NAMES = ("A", "B")
DEPARTMENTS = (
    ("CSE", "Computer Science & Engineering"),
    ("ECE", "Electronics & Communication Engineering"),
    ("EEE", "Electrical & Electronics Engineering"),
    ("MECH", "Mechanical Engineering"),
    ("CIVIL", "Civil Engineering"),
)

FIRST_NAMES = (
    "Aarav", "Ananya", "Ravi", "Priya", "Arjun", "Sneha", "Vikram", "Meera",
    "Rohan", "Kavya", "Aditya", "Isha", "Nikhil", "Pooja", "Karthik", "Divya",
    "Sai", "Neha", "Varun", "Anjali", "Manish", "Riya", "Amit", "Shreya",
    "Naveen", "Lakshmi", "Gaurav", "Tara", "Siddharth", "Fiona",
)
LAST_NAMES = (
    "Sharma", "Verma", "Rao", "Iyer", "Mehta", "Nair", "Reddy", "Gupta",
    "Patel", "Singh", "Kumar", "Joshi", "Kulkarni", "Menon", "Chowdhury",
    "Das", "Pillai", "Bose", "Saxena", "Chauhan",
)
CITIES = (
    "Bengaluru", "Chennai", "Hyderabad", "New Delhi", "Mumbai", "Pune",
    "Kolkata", "Jaipur", "Kochi", "Ahmedabad", "Lucknow", "Indore",
)
QUOTAS = ("General", "OBC", "SC", "ST", "EWS")
SUBJECTS = {
    "CSE": (
        "Programming in Python", "Data Structures", "Database Systems",
        "Operating Systems", "Computer Networks", "Artificial Intelligence",
    ),
    "ECE": (
        "Circuit Analysis", "Signals and Systems", "Digital Electronics",
        "Communication Systems", "VLSI Design", "Control Systems",
    ),
    "EEE": (
        "Electrical Circuits", "Electromagnetic Fields", "Machines",
        "Power Systems", "Electronics", "Measurements",
    ),
    "MECH": (
        "Engineering Mechanics", "Thermodynamics", "Fluid Mechanics",
        "Machine Design", "Manufacturing", "Heat Transfer",
    ),
    "CIVIL": (
        "Building Materials", "Surveying", "Structural Analysis",
        "Fluid Mechanics", "Geotechnical Engineering", "Concrete Technology",
    ),
}
NOTICES = (
    (
        "Semester begins on 1 July",
        "All first-year students must report to their section by 9:00 AM.",
        NoticeAudience.all,
    ),
    (
        "Library orientation",
        "The library orientation programme is scheduled for Friday.",
        NoticeAudience.role,
    ),
    (
        "CSE department workshop",
        "A workshop on artificial intelligence is open to CSE students.",
        NoticeAudience.department,
    ),
)

rng = random.Random(SEED)
COUNTS = (
    User, Department, Batch, Section, MentorGroup, Student, Subject,
    TeachingAssignment, Registration, Attendance, Mark, Exam, ExamSchedule,
    HallTicket, LeaveRequest, Notice, RollCounter,
)


def make_user(
    session: Session,
    username: str,
    full_name: str,
    role: Role,
    department_id: int | None,
    password: str,
    *,
    email: str | None = None,
) -> User:
    user = User(
        username=username,
        full_name=full_name,
        email=email or f"{username}@college.edu",
        # Demo accounts only; real accounts use hash_password's default cost.
        password_hash=hash_password(password, rounds=4),
        role=role,
        department_id=department_id,
        is_active=True,
        must_change_password=False,
        created_at=DEMO_NOW,
    )
    session.add(user)
    session.flush()
    return user


def indian_name() -> str:
    return f"{rng.choice(FIRST_NAMES)} {rng.choice(LAST_NAMES)}"


def phone_number() -> str:
    return f"9{rng.randint(100000000, 999999999)}"


def section_year_semester(admission_year: int) -> tuple[int, int]:
    """Current year and semester for a batch, as of today's date."""
    today = date.today()
    year = max(1, min(4, today.year - admission_year + 1))
    semester = (2 * year - 1) if today.month >= 7 else (2 * year)
    return year, semester


def working_days_before(today: date, count: int = 6) -> list[date]:
    """The last `count` working days (Monday-Saturday), excluding today.

    AH-09 requires today to stay free so the mentor can mark it live.
    """
    days: list[date] = []
    day = today - timedelta(days=1)
    while len(days) < count:
        if day.weekday() != 6:  # Monday = 0 ... Sunday = 6
            days.append(day)
        day -= timedelta(days=1)
    return list(reversed(days))


def reset_database() -> None:
    SQLModel.metadata.drop_all(engine)
    SQLModel.metadata.create_all(engine)

    # Best-effort clean of old demo uploads (OneDrive can lock directories).
    upload_root = PROJECT_ROOT / "app" / "static" / "uploads" / "registrations"
    if upload_root.exists():
        for path in upload_root.rglob("*"):
            try:
                if path.is_file():
                    path.unlink()
            except OSError:
                pass
        for path in sorted(
            upload_root.rglob("*"),
            key=lambda item: len(item.parts),
            reverse=True,
        ):
            try:
                if path.is_dir():
                    path.rmdir()
            except OSError:
                pass
    upload_root.mkdir(parents=True, exist_ok=True)


def seed() -> None:
    reset_database()
    first_student_roll = ""
    # (student, mentor who marks this student's section)
    students: list[tuple[Student, int]] = []
    attendance_records = 0
    below_75 = 0

    with Session(engine) as session:
        management = make_user(
            session,
            "management@college.edu",
            "College Management",
            Role.management,
            None,
            "Admin@123",
        )

        departments: list[Department] = []
        hods: list[User] = []
        for code, name in DEPARTMENTS:
            username = f"hod.{code.lower()}@college.edu"
            hod = make_user(
                session, username, f"{code} HOD", Role.hod, None, "Hod@123"
            )
            department = Department(
                code=code,
                name=name,
                intake=120,
                hod_user_id=hod.id,
            )
            session.add(department)
            session.flush()
            hod.department_id = department.id
            departments.append(department)
            hods.append(hod)

        trainers = [
            make_user(
                session,
                f"trainer{index}@college.edu",
                f"Trainer {index}",
                Role.trainer,
                None,
                "Trainer@123",
            )
            for index in range(1, 4)
        ]

        # Batches, sections, mentors and students.
        sections_by_key: dict[tuple[str, int, str], Section] = {}
        groups_by_section: dict[int, MentorGroup] = {}
        batches_by_key: dict[tuple[str, int], Batch] = {}

        for department in departments:
            for year in YEARS:
                batch = Batch(
                    department_id=department.id,
                    start_year=year,
                    end_year=year + 4,
                )
                session.add(batch)
                session.flush()
                batches_by_key[(department.code, year)] = batch

                for section_name in SECTION_NAMES:
                    current_year, semester = section_year_semester(year)
                    section = Section(
                        batch_id=batch.id,
                        name=section_name,
                        current_year=current_year,
                        current_semester=semester,
                        capacity=60,
                    )
                    session.add(section)
                    session.flush()
                    sections_by_key[(department.code, year, section_name)] = section

                    mentor_username = (
                        f"mentor.{department.code.lower()}."
                        f"{year}{section_name.lower()}@college.edu"
                    )
                    mentor = make_user(
                        session,
                        mentor_username,
                        indian_name(),
                        Role.mentor,
                        department.id,
                        "Mentor@123",
                    )
                    group = MentorGroup(
                        section_id=section.id,
                        name="G1",
                        mentor_user_id=mentor.id,
                        capacity=30,
                    )
                    session.add(group)
                    session.flush()
                    groups_by_section[section.id] = group

            # 25 students per department/year => 12 or 13 per section.
            for year in YEARS:
                batch = batches_by_key[(department.code, year)]
                for index, section_name in enumerate(SECTION_NAMES):
                    section = sections_by_key[(department.code, year, section_name)]
                    group = groups_by_section[section.id]
                    target = 13 if index == 0 else 12
                    for _ in range(target):
                        full_name = indian_name()
                        roll_number = next_roll_number(
                            session, department, year
                        )
                        if not first_student_roll:
                            first_student_roll = roll_number
                        email = (
                            f"{full_name.split()[0].lower()}."
                            f"{full_name.split()[1].lower()}"
                            f"{roll_number}@example.com"
                        )
                        user = make_user(
                            session,
                            roll_number,
                            full_name,
                            Role.student,
                            department.id,
                            "Student@123",
                            email=email,
                        )
                        student = Student(
                            user_id=user.id,
                            roll_number=roll_number,
                            full_name=full_name,
                            dob=date(2008, rng.randint(1, 12), rng.randint(1, 28)),
                            gender=rng.choice(("Male", "Female")),
                            phone=phone_number(),
                            email=email,
                            parent_name=indian_name(),
                            department_id=department.id,
                            batch_id=batch.id,
                            section_id=section.id,
                            mentor_group_id=group.id,
                            quota=rng.choice(QUOTAS),
                            admission_year=year,
                            status=StudentStatus.active,
                            created_at=DEMO_NOW,
                        )
                        session.add(student)
                        students.append((student, group.mentor_user_id))

        # Past attendance: 6 working days x 6 periods = 36 records per student.
        # One batch add/commit keeps the whole seed well under 10 seconds.
        session.flush()  # Assign ids to the last batch of students.
        days = working_days_before(date.today())
        slots = [(day, period) for day in days for period in range(1, 7)]
        attendance: list[Attendance] = []
        indexes = list(range(len(students)))
        # Exact band sizes keep "about 10%" and "about 85%" stable every run.
        at_risk_list = rng.sample(indexes, round(len(indexes) * 0.10))
        at_risk = set(at_risk_list)
        remaining = [index for index in indexes if index not in at_risk]
        normal = set(rng.sample(remaining, round(len(indexes) * 0.85)))
        below_75 = len(at_risk)

        for index, (student, mentor_id) in enumerate(students):
            if index in at_risk:
                missing = rng.randint(10, 14)  # below 75%
            elif index in normal:
                missing = rng.randint(2, 7)  # 80-95%
            else:
                missing = rng.randint(0, 1)  # 97-100%
            absent_slots = set(rng.sample(range(len(slots)), missing))

            for index, (day, period) in enumerate(slots):
                if index in absent_slots:
                    status = AttendanceStatus.absent
                elif rng.random() < 0.02:
                    status = AttendanceStatus.late
                else:
                    status = AttendanceStatus.present
                attendance.append(
                    Attendance(
                        student_id=student.id,
                        section_id=student.section_id,
                        date=day,
                        period=period,
                        status=status,
                        marked_by_user_id=mentor_id,
                    )
                )
        session.add_all(attendance)
        attendance_records = len(attendance)

        # Approved leave days for a few at-risk students. The student view
        # labels these days "Leave" and counts their periods as absent.
        for offset, student_index in enumerate(at_risk_list[:4]):
            leave_day = days[offset % len(days)]
            session.add(
                LeaveRequest(
                    student_id=students[student_index][0].id,
                    from_date=leave_day,
                    to_date=leave_day,
                    reason="Family event",
                    status=LeaveStatus.approved,
                    decided_by_user_id=students[student_index][1],
                )
            )

        # Subjects and teaching assignments.
        assignment_index = 0
        for department in departments:
            for year in YEARS:
                for subject_index, subject_name in enumerate(
                    SUBJECTS[department.code]
                ):
                    subject = Subject(
                        code=(
                            f"{department.code}{year % 100}"
                            f"{subject_index + 1:02d}"
                        ),
                        name=subject_name,
                        department_id=department.id,
                        year=year,
                        semester=section_year_semester(year)[1],
                        credits=3 if subject_index % 2 else 4,
                    )
                    session.add(subject)
                    session.flush()
                    section = sections_by_key[
                        (department.code, year, SECTION_NAMES[subject_index % 2])
                    ]
                    session.add(
                        TeachingAssignment(
                            subject_id=subject.id,
                            section_id=section.id,
                            teacher_user_id=trainers[assignment_index % 3].id,
                        )
                    )
                    assignment_index += 1

        # Registrations: 6 pending, 1 sent back, 1 rejected per department.
        statuses = [RegistrationStatus.pending] * 6 + [
            RegistrationStatus.correction,
            RegistrationStatus.rejected,
        ]
        reference = 0
        for department in departments:
            for status in statuses:
                reference += 1
                ref_no = f"REG-{settings.ADMISSION_YEAR}-{reference:05d}"
                full_name = indian_name()
                remarks = (
                    "Please upload a clearer ID proof."
                    if status == RegistrationStatus.correction
                    else "Entrance rank could not be verified."
                    if status == RegistrationStatus.rejected
                    else None
                )
                session.add(
                    Registration(
                        reference_no=ref_no,
                        full_name=full_name,
                        dob=date(2008, rng.randint(1, 12), rng.randint(1, 28)),
                        gender=rng.choice(("Male", "Female")),
                        phone=phone_number(),
                        email=(
                            f"{full_name.split()[0].lower()}@example.com"
                        ),
                        parent_name=indian_name(),
                        department_id=department.id,
                        quota=rng.choice(QUOTAS),
                        entrance_rank=rng.randint(100, 5000),
                        tenth_percent=round(rng.uniform(65, 98), 1),
                        inter_percent=round(rng.uniform(62, 98), 1),
                        photo_path=(
                            f"/static/uploads/registrations/{ref_no}/photo.png"
                        ),
                        marks_memo_path=(
                            f"/static/uploads/registrations/{ref_no}/"
                            "marks_memo.pdf"
                        ),
                        id_proof_path=(
                            f"/static/uploads/registrations/{ref_no}/id_proof.jpg"
                        ),
                        status=status,
                        hod_remarks=remarks,
                        submitted_at=DEMO_NOW - timedelta(days=reference % 20),
                    )
                )

        for title, body, audience in NOTICES:
            session.add(
                Notice(
                    title=title,
                    body=body,
                    audience=audience,
                    department_id=None,
                    section_id=None,
                    role=None,
                    created_by_user_id=management.id,
                    created_at=DEMO_NOW,
                )
            )

        session.commit()

    print("Demo data loaded into a fresh database.")
    print("DEMO passwords are for demonstration only - never use them for real users.")
    print()
    print("Demo logins (one per role):")
    print("  Management : management@college.edu / Admin@123")
    print("  HOD        : hod.cse@college.edu / Hod@123")
    print("  Mentor     : mentor.cse.2026a@college.edu / Mentor@123")
    print("  Trainer    : trainer1@college.edu / Trainer@123")
    print(f"  Student    : {first_student_roll} / Student@123")
    print(f"  City sample: {', '.join(CITIES[:4])}")
    print()
    print(f"Attendance records: {attendance_records}")
    print(f"Students below 75% attendance: {below_75}")
    print()
    print("Record counts:")
    with Session(engine) as session:
        for model in COUNTS:
            count = session.exec(
                select(func.count()).select_from(model)
            ).one()
            print(f"  {model.__tablename__}: {count}")


if __name__ == "__main__":
    seed()
