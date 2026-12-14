"""Create one HOD account per branch so the approval screens can be tested.

Run after scripts/seed_departments.py. Safe to re-run.
Demo password for every HOD: Hod@123
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlmodel import Session, select

from app.database import create_db_and_tables, engine
from app.models.aca import Department
from app.models.users import Role, User
from app.security import hash_password

DEMO_PASSWORD = "Hod@123"


def main() -> None:
    create_db_and_tables()
    with Session(engine) as session:
        departments = session.exec(select(Department).order_by(Department.code)).all()
        for department in departments:
            username = f"hod.{department.code.lower()}@college.edu"
            user = session.exec(select(User).where(User.username == username)).first()
            if user is None:
                user = User(
                    username=username,
                    full_name=f"{department.code} HOD",
                    email=username,
                    password_hash=hash_password(DEMO_PASSWORD),
                    role=Role.hod,
                    department_id=department.id,
                    is_active=True,
                    must_change_password=False,
                )
                session.add(user)
                session.flush()
                print(f"Created {username} / {DEMO_PASSWORD}")
            department.hod_user_id = user.id
            session.add(department)
        session.commit()
        print("HOD accounts ready.")


if __name__ == "__main__":
    main()
