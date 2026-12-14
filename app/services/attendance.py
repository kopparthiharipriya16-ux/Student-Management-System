"""Read-only attendance calculations for a student.

No FastAPI code here: the router passes a SQLModel session and a Student, and
gets plain dictionaries back. Attendance is always read from the database, so
anything the mentor saves is visible on the next page load.
"""
import calendar
from datetime import date, timedelta

from sqlmodel import Session, select

from app.models.aca import Section, Student, Subject
from app.models.later import (
    Attendance,
    AttendanceStatus,
    LeaveRequest,
    LeaveStatus,
)
from app.models.users import Role

PASSING_PERCENT = 75
PERIODS_PER_DAY = 6


def timetable(session: Session, student: Student) -> list[Subject]:
    """The current semester's six subjects, in fixed period order."""
    section = session.get(Section, student.section_id)
    statement = select(Subject).where(
        Subject.department_id == student.department_id,
        Subject.year == student.admission_year,
    )
    if section is not None:
        statement = statement.where(Subject.semester == section.current_semester)
    return session.exec(statement.order_by(Subject.id)).all()[:PERIODS_PER_DAY]


def approved_leave_dates(session: Session, student: Student) -> set[date]:
    """Every date covered by an approved leave request."""
    requests = session.exec(
        select(LeaveRequest).where(
            LeaveRequest.student_id == student.id,
            LeaveRequest.status == LeaveStatus.approved,
        )
    ).all()

    dates: set[date] = set()
    for request in requests:
        day = request.from_date
        while day <= request.to_date:
            dates.add(day)
            day += timedelta(days=1)
    return dates


def effective_statuses(
    session: Session,
    student: Student,
) -> tuple[dict[tuple[date, int], AttendanceStatus], set[date]]:
    """Stored statuses with approved leave days counted as absent."""
    leave_dates = approved_leave_dates(session, student)
    records = session.exec(
        select(Attendance).where(Attendance.student_id == student.id)
    ).all()

    statuses: dict[tuple[date, int], AttendanceStatus] = {}
    for record in records:
        status = (
            AttendanceStatus.absent
            if record.date in leave_dates
            else record.status
        )
        statuses[(record.date, record.period)] = status
    return statuses, leave_dates


def display_status(status: AttendanceStatus, on_leave: bool) -> str:
    if on_leave:
        return "Leave"
    value = status.value if hasattr(status, "value") else str(status)
    return value.capitalize()


def attendance_summary(session: Session, student: Student) -> dict:
    """Everything the Attendance page needs, derived from live database rows."""
    statuses, leave_dates = effective_statuses(session, student)
    held = len(statuses)
    present = sum(
        1 for status in statuses.values() if status == AttendanceStatus.present
    )
    late = sum(1 for status in statuses.values() if status == AttendanceStatus.late)
    absent = sum(
        1 for status in statuses.values() if status == AttendanceStatus.absent
    )
    attended = present + late  # SA-03: late counts as present.
    percent = attended * 100 / held if held else 0.0
    is_good = percent >= PASSING_PERCENT

    if is_good:
        # Largest number of extra periods that keeps attended/(held+extra) >= 75%.
        can_miss = max(0, (4 * attended - 3 * held) // 3)
        streak_needed = 0
    else:
        can_miss = 0
        # Smallest streak of attended periods that reaches 75%.
        streak_needed = max(0, 3 * held - 4 * attended)

    subjects = timetable(session, student)
    subject_rows = []
    for period, subject in enumerate(subjects, start=1):
        subject_statuses = [
            status
            for (_day, day_period), status in statuses.items()
            if day_period == period
        ]
        subject_held = len(subject_statuses)
        subject_attended = sum(
            1
            for status in subject_statuses
            if status in (AttendanceStatus.present, AttendanceStatus.late)
        )
        subject_percent = (
            subject_attended * 100 / subject_held if subject_held else 0.0
        )
        subject_rows.append(
            {
                "period": period,
                "name": subject.name,
                "code": subject.code,
                "held": subject_held,
                "attended": subject_attended,
                "percent": subject_percent,
                "percent_text": f"{subject_percent:.1f}",
                "at_risk": subject_percent < PASSING_PERCENT,
            }
        )

    today = date.today()
    month_weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(
        today.year, today.month
    )
    calendar_rows = []
    for week in month_weeks:
        cells = []
        for day_number in week:
            if day_number == 0:
                cells.append(None)
                continue
            day = date(today.year, today.month, day_number)
            day_statuses = [
                status
                for (status_day, _period), status in statuses.items()
                if status_day == day
            ]
            on_leave = day in leave_dates and bool(day_statuses)
            if day.weekday() == 6 or not day_statuses:
                colour = "grey"
            else:
                missing = sum(
                    1 for status in day_statuses if status == AttendanceStatus.absent
                )
                if on_leave or missing == len(day_statuses):
                    colour = "red"
                elif missing:
                    colour = "amber"
                else:
                    colour = "green"
            cells.append(
                {
                    "day": day_number,
                    "date": day,
                    "iso": day.isoformat(),
                    "colour": colour,
                    "on_leave": on_leave,
                    "has_classes": bool(day_statuses),
                }
            )
        calendar_rows.append(cells)

    return {
        "held": held,
        "present": present,
        "late": late,
        "absent": absent,
        "attended": attended,
        "percent": percent,
        "percent_text": f"{percent:.1f}",
        "is_good": is_good,
        "can_miss": can_miss,
        "streak_needed": streak_needed,
        "subject_rows": subject_rows,
        "calendar_rows": calendar_rows,
        "month_name": today.strftime("%B %Y"),
        "weekday_names": ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"),
    }


def day_detail(
    session: Session,
    student: Student,
    day: date,
) -> dict | None:
    """One day's six periods, or None when that day has no classes."""
    statuses, leave_dates = effective_statuses(session, student)
    on_leave = day in leave_dates
    periods = []
    for period, subject in enumerate(timetable(session, student), start=1):
        status = statuses.get((day, period))
        periods.append(
            {
                "period": period,
                "subject": subject.name,
                "code": subject.code,
                "status": display_status(status, on_leave) if status else "-",
                "bad": (
                    status == AttendanceStatus.absent or on_leave
                    if status
                    else False
                ),
            }
        )
    if not any(item["status"] != "-" for item in periods):
        return None
    return {"date": day, "on_leave": on_leave, "periods": periods}
