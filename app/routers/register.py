"""Public, login-free student registration flow."""
import re
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, File, Form, Request, UploadFile
from fastapi.responses import RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlmodel import Session, select

from app.config import settings
from app.database import get_session
from app.models.aca import Department, Student
from app.models.registration import Registration, RegistrationStatus

router = APIRouter(prefix="/register", tags=["Registration"])

BASE_DIR = Path(__file__).resolve().parent.parent.parent
templates = Jinja2Templates(directory=str(BASE_DIR / "app" / "templates"))

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".pdf"}
MAX_UPLOAD_BYTES = 2 * 1024 * 1024
UPLOAD_ROOT = BASE_DIR / "app" / "static" / "uploads" / "registrations"

REQUIRED_TEXT = (
    ("full_name", "Full name"),
    ("dob", "Date of birth"),
    ("gender", "Gender"),
    ("phone", "Phone number"),
    ("email", "Email"),
    ("parent_name", "Parent or guardian name"),
    ("department_id", "Branch"),
    ("quota", "Quota"),
    ("tenth_percent", "10th percentage"),
    ("inter_percent", "Intermediate percentage"),
)

UPLOAD_FIELDS = (
    ("photo", "Photo"),
    ("marks_memo", "Marks memo"),
    ("id_proof", "ID proof"),
)


# --------------------------------------------------------------------------- #
# Helpers
# --------------------------------------------------------------------------- #

def find_registration(session: Session, reference_no: str) -> Optional[Registration]:
    return session.exec(
        select(Registration).where(Registration.reference_no == reference_no)
    ).first()


def next_reference_no(session: Session) -> str:
    highest_id = session.exec(select(func.max(Registration.id))).one() or 0
    return f"REG-{settings.ADMISSION_YEAR}-{int(highest_id) + 1:05d}"


def form_values(
    full_name: str = "",
    dob: str = "",
    gender: str = "",
    phone: str = "",
    email: str = "",
    parent_name: str = "",
    department_id: str = "",
    quota: str = "",
    entrance_rank: str = "",
    tenth_percent: str = "",
    inter_percent: str = "",
) -> dict:
    return {
        "full_name": full_name,
        "dob": dob,
        "gender": gender,
        "phone": phone,
        "email": email,
        "parent_name": parent_name,
        "department_id": department_id,
        "quota": quota,
        "entrance_rank": entrance_rank,
        "tenth_percent": tenth_percent,
        "inter_percent": inter_percent,
    }


def values_from(registration: Registration) -> dict:
    return {
        "full_name": registration.full_name,
        "dob": registration.dob.isoformat(),
        "gender": registration.gender,
        "phone": registration.phone,
        "email": registration.email,
        "parent_name": registration.parent_name,
        "department_id": str(registration.department_id),
        "quota": registration.quota,
        "entrance_rank": (
            str(registration.entrance_rank)
            if registration.entrance_rank is not None
            else ""
        ),
        "tenth_percent": f"{registration.tenth_percent:g}",
        "inter_percent": f"{registration.inter_percent:g}",
    }


def validate(values: dict, session: Session, errors: list[str]) -> dict:
    """Validate the text fields and return cleaned values."""
    cleaned = {}
    for field, label in REQUIRED_TEXT:
        value = (values.get(field) or "").strip()
        if not value:
            errors.append(f"{label} is required.")
        cleaned[field] = value

    phone = cleaned["phone"]
    if phone and not re.fullmatch(r"\d{10}", phone):
        errors.append("Phone number must be exactly 10 digits.")

    email = cleaned["email"]
    if email and "@" not in email:
        errors.append("Enter a valid email address.")

    department = None
    if cleaned["department_id"]:
        try:
            department = session.get(Department, int(cleaned["department_id"]))
        except ValueError:
            department = None
    if department is None:
        errors.append("Select a valid branch.")
    cleaned["department"] = department

    dob = None
    if cleaned["dob"]:
        try:
            dob = date.fromisoformat(cleaned["dob"])
        except ValueError:
            errors.append("Enter a valid date of birth.")
        else:
            today = date.today()
            age = (
                today.year
                - dob.year
                - ((today.month, today.day) < (dob.month, dob.day))
            )
            if dob > today:
                errors.append("Date of birth cannot be in the future.")
            elif age < 16:
                errors.append("Student must be at least 16 years old.")
    cleaned["dob"] = dob

    for field, label in (
        ("tenth_percent", "10th percentage"),
        ("inter_percent", "Intermediate percentage"),
    ):
        try:
            percentage = float(cleaned[field])
        except (TypeError, ValueError):
            errors.append(f"{label} is required and must be a number.")
            percentage = None
        else:
            if not 0 <= percentage <= 100:
                errors.append(f"{label} must be between 0 and 100.")
        cleaned[field] = percentage

    entrance_rank = None
    rank_raw = (values.get("entrance_rank") or "").strip()
    if rank_raw:
        try:
            entrance_rank = int(rank_raw)
        except ValueError:
            errors.append("Entrance rank must be a whole number.")
    cleaned["entrance_rank"] = entrance_rank

    return cleaned


async def collect_uploads(
    photo: Optional[UploadFile],
    marks_memo: Optional[UploadFile],
    id_proof: Optional[UploadFile],
    errors: list[str],
    required: bool = True,
) -> dict:
    """Read and check each upload; return {field: (bytes, extension)}."""
    files = {}
    for field, label, upload in (
        ("photo", "Photo", photo),
        ("marks_memo", "Marks memo", marks_memo),
        ("id_proof", "ID proof", id_proof),
    ):
        filename = getattr(upload, "filename", "") or ""
        if not filename:
            if required:
                errors.append(f"{label} is required.")
            continue

        extension = Path(filename).suffix.lower()
        if extension not in ALLOWED_EXTENSIONS:
            errors.append(
                f"{label} must be a JPG, PNG or PDF file."
            )
            continue

        content = await upload.read()
        if len(content) > MAX_UPLOAD_BYTES:
            errors.append(f"{label} must be 2 MB or smaller.")
            continue
        if not content:
            errors.append(f"{label} cannot be an empty file.")
            continue

        files[field] = (content, extension)
    return files


def save_uploads(folder: Path, files: dict) -> dict:
    """Write uploads into <folder> and return their static URL paths."""
    folder.mkdir(parents=True, exist_ok=True)
    paths = {}
    for field, (content, extension) in files.items():
        filename = f"{field}{extension}"
        (folder / filename).write_bytes(content)
        paths[field] = f"/static/uploads/registrations/{folder.name}/{filename}"
    return paths


def render_form(
    request: Request,
    session: Session,
    values: dict,
    errors: list[str],
    *,
    edit: bool = False,
    reference_no: str = "",
    status_code: int = 200,
):
    return templates.TemplateResponse(
        request=request,
        name="register/edit.html" if edit else "register/index.html",
        context={
            "departments": session.exec(
                select(Department).order_by(Department.name)
            ).all(),
            "values": values,
            "errors": errors,
            "reference_no": reference_no,
        },
        status_code=status_code,
    )


def registration_context(
    request: Request,
    session: Session,
    reference_no: str = "",
) -> Registration | None:
    """Shared context builder for the status page."""
    registration = find_registration(session, reference_no) if reference_no else None
    department = None
    roll_number = None
    if registration:
        department = session.get(Department, registration.department_id)
        if registration.student_id:
            student = session.get(Student, registration.student_id)
            roll_number = student.roll_number if student else None

    return templates.TemplateResponse(
        request=request,
        name="register/status.html",
        context={
            "registration": registration,
            "reference_no": reference_no,
            "not_found": bool(reference_no and not registration),
            "department": department,
            "roll_number": roll_number,
        },
    )


# --------------------------------------------------------------------------- #
# Routes
# --------------------------------------------------------------------------- #

@router.get("")
def register_page(
    request: Request,
    session: Session = Depends(get_session),
):
    return render_form(request, session, form_values(), [])


@router.post("")
async def submit_registration(
    request: Request,
    full_name: str = Form(""),
    dob: str = Form(""),
    gender: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    parent_name: str = Form(""),
    department_id: str = Form(""),
    quota: str = Form(""),
    entrance_rank: str = Form(""),
    tenth_percent: str = Form(""),
    inter_percent: str = Form(""),
    photo: Optional[UploadFile] = File(None),
    marks_memo: Optional[UploadFile] = File(None),
    id_proof: Optional[UploadFile] = File(None),
    session: Session = Depends(get_session),
):
    values = form_values(
        full_name, dob, gender, phone, email, parent_name,
        department_id, quota, entrance_rank, tenth_percent, inter_percent,
    )
    errors: list[str] = []
    cleaned = validate(values, session, errors)
    files = await collect_uploads(photo, marks_memo, id_proof, errors)

    if errors:
        return render_form(request, session, values, errors, status_code=400)

    reference_no = next_reference_no(session)
    paths = save_uploads(UPLOAD_ROOT / reference_no, files)

    registration = Registration(
        reference_no=reference_no,
        full_name=cleaned["full_name"],
        dob=cleaned["dob"],
        gender=cleaned["gender"],
        phone=cleaned["phone"],
        email=cleaned["email"],
        parent_name=cleaned["parent_name"],
        department_id=cleaned["department"].id,
        quota=cleaned["quota"],
        entrance_rank=cleaned["entrance_rank"],
        tenth_percent=cleaned["tenth_percent"],
        inter_percent=cleaned["inter_percent"],
        photo_path=paths["photo"],
        marks_memo_path=paths["marks_memo"],
        id_proof_path=paths["id_proof"],
        status=RegistrationStatus.pending,
        submitted_at=datetime.now(timezone.utc),
    )
    session.add(registration)
    session.commit()

    return RedirectResponse(
        url=f"/register/done/{reference_no}",
        status_code=303,
    )


@router.get("/done/{reference_no}")
def registration_done(
    request: Request,
    reference_no: str,
    session: Session = Depends(get_session),
):
    registration = find_registration(session, reference_no)
    if registration is None:
        return RedirectResponse(url="/register/status", status_code=303)

    return templates.TemplateResponse(
        request=request,
        name="register/done.html",
        context={"registration": registration},
    )


@router.get("/status")
def registration_status(
    request: Request,
    reference_no: str = "",
    session: Session = Depends(get_session),
):
    return registration_context(request, session, reference_no.strip())


@router.get("/edit/{reference_no}")
def edit_registration(
    request: Request,
    reference_no: str,
    session: Session = Depends(get_session),
):
    registration = find_registration(session, reference_no)
    if (
        registration is None
        or registration.status != RegistrationStatus.correction
    ):
        return RedirectResponse(url="/register/status", status_code=303)

    return render_form(
        request,
        session,
        values_from(registration),
        [],
        edit=True,
        reference_no=reference_no,
    )


@router.post("/edit/{reference_no}")
async def resubmit_registration(
    request: Request,
    reference_no: str,
    full_name: str = Form(""),
    dob: str = Form(""),
    gender: str = Form(""),
    phone: str = Form(""),
    email: str = Form(""),
    parent_name: str = Form(""),
    department_id: str = Form(""),
    quota: str = Form(""),
    entrance_rank: str = Form(""),
    tenth_percent: str = Form(""),
    inter_percent: str = Form(""),
    photo: Optional[UploadFile] = File(None),
    marks_memo: Optional[UploadFile] = File(None),
    id_proof: Optional[UploadFile] = File(None),
    session: Session = Depends(get_session),
):
    registration = find_registration(session, reference_no)
    if (
        registration is None
        or registration.status != RegistrationStatus.correction
    ):
        return RedirectResponse(url="/register/status", status_code=303)

    values = form_values(
        full_name, dob, gender, phone, email, parent_name,
        department_id, quota, entrance_rank, tenth_percent, inter_percent,
    )
    errors: list[str] = []
    cleaned = validate(values, session, errors)
    files = await collect_uploads(
        photo, marks_memo, id_proof, errors, required=False
    )

    if errors:
        return render_form(
            request,
            session,
            values,
            errors,
            edit=True,
            reference_no=reference_no,
            status_code=400,
        )

    paths = save_uploads(UPLOAD_ROOT / registration.reference_no, files)

    registration.full_name = cleaned["full_name"]
    registration.dob = cleaned["dob"]
    registration.gender = cleaned["gender"]
    registration.phone = cleaned["phone"]
    registration.email = cleaned["email"]
    registration.parent_name = cleaned["parent_name"]
    registration.department_id = cleaned["department"].id
    registration.quota = cleaned["quota"]
    registration.entrance_rank = cleaned["entrance_rank"]
    registration.tenth_percent = cleaned["tenth_percent"]
    registration.inter_percent = cleaned["inter_percent"]
    registration.photo_path = paths.get("photo", registration.photo_path)
    registration.marks_memo_path = paths.get(
        "marks_memo", registration.marks_memo_path
    )
    registration.id_proof_path = paths.get("id_proof", registration.id_proof_path)
    registration.status = RegistrationStatus.pending
    registration.hod_remarks = None
    registration.decided_at = None
    registration.decided_by_user_id = None
    registration.submitted_at = datetime.now(timezone.utc)

    session.add(registration)
    session.commit()

    return RedirectResponse(
        url=f"/register/status?reference_no={registration.reference_no}",
        status_code=303,
    )
