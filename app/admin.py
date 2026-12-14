"""SQLAdmin screens for Management.

Only users with the Management role can sign in. The admin session is signed
with the application's SECRET_KEY by SQLAdmin's AuthenticationBackend.
"""
from fastapi import FastAPI, Request
from sqlalchemy import or_
from sqladmin import Admin, ModelView
from sqladmin.authentication import AuthenticationBackend
from sqlmodel import Session, select

from app.config import settings
from app.database import engine
from app.models.aca import (
    Batch,
    Department,
    MentorGroup,
    Section,
    Student,
    Subject,
    TeachingAssignment,
)
from app.models.later import (
    Attendance,
    Exam,
    ExamSchedule,
    HallTicket,
    LeaveRequest,
    Mark,
    Notice,
)
from app.models.registration import Registration
from app.models.users import Role, User
from app.security import verify_password


class AdminAuth(AuthenticationBackend):
    """Check admin credentials against the application's User table."""

    async def login(self, request: Request) -> bool:
        form = await request.form()
        username = str(form.get("username") or "").strip()
        password = str(form.get("password") or "")

        with Session(engine) as session:
            user = session.exec(
                select(User).where(
                    or_(
                        User.username == username,
                        User.email == username,
                    )
                )
            ).first()

            allowed = bool(
                user
                and user.is_active
                and user.role == Role.management
                and verify_password(password, user.password_hash)
            )
            user_id = user.id if user else None

        if not allowed:
            return False

        request.session["user_id"] = user_id
        return True

    async def logout(self, request: Request) -> bool:
        request.session.clear()
        return True

    async def authenticate(self, request: Request) -> bool:
        user_id = request.session.get("user_id")
        if not user_id:
            return False

        with Session(engine) as session:
            user = session.get(User, int(user_id))
            return bool(
                user
                and user.is_active
                and user.role == Role.management
            )


class UserAdmin(ModelView, model=User):
    category = "People"
    name = "User"
    name_plural = "Users"
    icon = "fa-solid fa-users"

    column_list = [
        User.id,
        User.username,
        User.full_name,
        User.email,
        User.role,
        User.department_id,
        User.is_active,
        User.must_change_password,
        User.created_at,
    ]
    column_searchable_list = [User.username, User.role]
    # A password hash is never listed, shown in detail or offered in a form.
    column_details_exclude_list = ["password_hash"]
    column_export_exclude_list = ["password_hash"]
    column_import_exclude_list = ["password_hash"]
    form_columns = [
        User.username,
        User.full_name,
        User.email,
        User.role,
        User.department_id,
        User.is_active,
        User.must_change_password,
    ]


class StudentAdmin(ModelView, model=Student):
    category = "People"
    name = "Student"
    name_plural = "Students"
    icon = "fa-solid fa-user-graduate"

    column_list = [
        Student.id,
        Student.roll_number,
        Student.full_name,
        Student.department_id,
        Student.section_id,
        Student.mentor_group_id,
        Student.admission_year,
        Student.status,
    ]
    column_searchable_list = [Student.roll_number, Student.full_name]


class DepartmentAdmin(ModelView, model=Department):
    category = "Academics"
    name = "Department"
    name_plural = "Departments"
    icon = "fa-solid fa-building-columns"

    column_list = [
        Department.id,
        Department.code,
        Department.name,
        Department.intake,
        Department.hod_user_id,
    ]
    column_searchable_list = [Department.code, Department.name]


class BatchAdmin(ModelView, model=Batch):
    category = "Academics"
    name = "Batch"
    name_plural = "Batches"
    icon = "fa-solid fa-layer-group"

    column_list = [
        Batch.id,
        Batch.department_id,
        Batch.start_year,
        Batch.end_year,
    ]


class SectionAdmin(ModelView, model=Section):
    category = "Academics"
    name = "Section"
    name_plural = "Sections"
    icon = "fa-solid fa-chalkboard"

    column_list = [
        Section.id,
        Section.batch_id,
        Section.name,
        Section.current_year,
        Section.current_semester,
        Section.capacity,
    ]


class MentorGroupAdmin(ModelView, model=MentorGroup):
    category = "Academics"
    name = "Mentor group"
    name_plural = "Mentor groups"
    icon = "fa-solid fa-people-group"

    column_list = [
        MentorGroup.id,
        MentorGroup.section_id,
        MentorGroup.name,
        MentorGroup.mentor_user_id,
        MentorGroup.capacity,
    ]


class SubjectAdmin(ModelView, model=Subject):
    category = "Academics"
    name = "Subject"
    name_plural = "Subjects"
    icon = "fa-solid fa-book"

    column_list = [
        Subject.id,
        Subject.code,
        Subject.name,
        Subject.department_id,
        Subject.year,
        Subject.semester,
        Subject.credits,
    ]
    column_searchable_list = [Subject.code, Subject.name]


class TeachingAssignmentAdmin(ModelView, model=TeachingAssignment):
    category = "Academics"
    name = "Teaching assignment"
    name_plural = "Teaching assignments"
    icon = "fa-solid fa-chalkboard-user"

    column_list = [
        TeachingAssignment.id,
        TeachingAssignment.subject_id,
        TeachingAssignment.section_id,
        TeachingAssignment.teacher_user_id,
    ]


class RegistrationAdmin(ModelView, model=Registration):
    category = "Admissions"
    name = "Registration"
    name_plural = "Registrations"
    icon = "fa-solid fa-file-lines"

    column_list = [
        Registration.id,
        Registration.reference_no,
        Registration.full_name,
        Registration.department_id,
        Registration.quota,
        Registration.status,
        Registration.submitted_at,
    ]
    column_searchable_list = [Registration.reference_no, Registration.status]


class AttendanceAdmin(ModelView, model=Attendance):
    category = "Exams and attendance"
    name = "Attendance"
    name_plural = "Attendance"
    icon = "fa-solid fa-calendar-check"

    column_list = [
        Attendance.id,
        Attendance.student_id,
        Attendance.section_id,
        Attendance.date,
        Attendance.period,
        Attendance.status,
        Attendance.marked_by_user_id,
    ]


class MarkAdmin(ModelView, model=Mark):
    category = "Exams and attendance"
    name = "Mark"
    name_plural = "Marks"
    icon = "fa-solid fa-award"

    column_list = [
        Mark.id,
        Mark.student_id,
        Mark.subject_id,
        Mark.exam_type,
        Mark.max_marks,
        Mark.marks_obtained,
        Mark.entered_by_user_id,
    ]


class ExamAdmin(ModelView, model=Exam):
    category = "Exams and attendance"
    name = "Exam"
    name_plural = "Exams"
    icon = "fa-solid fa-file-pen"

    column_list = [
        Exam.id,
        Exam.name,
        Exam.department_id,
        Exam.year,
        Exam.semester,
        Exam.start_date,
        Exam.end_date,
        Exam.is_published,
    ]
    column_searchable_list = [Exam.name]


class ExamScheduleAdmin(ModelView, model=ExamSchedule):
    category = "Exams and attendance"
    name = "Exam schedule"
    name_plural = "Exam schedules"
    icon = "fa-solid fa-calendar-day"

    column_list = [
        ExamSchedule.id,
        ExamSchedule.exam_id,
        ExamSchedule.subject_id,
        ExamSchedule.exam_date,
        ExamSchedule.session,
        ExamSchedule.room,
    ]


class HallTicketAdmin(ModelView, model=HallTicket):
    category = "Exams and attendance"
    name = "Hall ticket"
    name_plural = "Hall tickets"
    icon = "fa-solid fa-ticket"

    column_list = [
        HallTicket.id,
        HallTicket.exam_id,
        HallTicket.student_id,
        HallTicket.ticket_no,
        HallTicket.is_eligible,
        HallTicket.generated_at,
    ]
    column_searchable_list = [HallTicket.ticket_no]


class LeaveRequestAdmin(ModelView, model=LeaveRequest):
    category = "Exams and attendance"
    name = "Leave request"
    name_plural = "Leave requests"
    icon = "fa-solid fa-envelope-open-text"

    column_list = [
        LeaveRequest.id,
        LeaveRequest.student_id,
        LeaveRequest.from_date,
        LeaveRequest.to_date,
        LeaveRequest.reason,
        LeaveRequest.status,
        LeaveRequest.decided_by_user_id,
    ]


class NoticeAdmin(ModelView, model=Notice):
    category = "Exams and attendance"
    name = "Notice"
    name_plural = "Notices"
    icon = "fa-solid fa-bullhorn"

    column_list = [
        Notice.id,
        Notice.title,
        Notice.audience,
        Notice.department_id,
        Notice.section_id,
        Notice.role,
        Notice.created_at,
    ]
    column_searchable_list = [Notice.title]


ADMIN_VIEWS = (
    UserAdmin,
    StudentAdmin,
    DepartmentAdmin,
    BatchAdmin,
    SectionAdmin,
    MentorGroupAdmin,
    SubjectAdmin,
    TeachingAssignmentAdmin,
    RegistrationAdmin,
    AttendanceAdmin,
    MarkAdmin,
    ExamAdmin,
    ExamScheduleAdmin,
    HallTicketAdmin,
    LeaveRequestAdmin,
    NoticeAdmin,
)


def setup_admin(app: FastAPI) -> None:
    """Mount the SQLAdmin site at /admin."""
    admin = Admin(
        app=app,
        engine=engine,
        title="GIST SMS Admin",
        authentication_backend=AdminAuth(secret_key=settings.SECRET_KEY),
    )
    for view in ADMIN_VIEWS:
        admin.add_view(view)
    return admin
