
import sys
from pathlib import Path

# Add the project root to Python's import path.
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlmodel import Session, select

from app.database import engine, create_db_and_tables
from app.models.users import User, Role
from app.security import hash_password


ADMIN_EMAIL = "management@college.edu"
ADMIN_PASSWORD = "Admin@123"


def create_admin():
    # Ensure all registered model tables exist.
    create_db_and_tables()

    with Session(engine) as session:
        statement = select(User).where(
            User.username == ADMIN_EMAIL
        )

        existing_user = session.exec(statement).first()

        if existing_user:
            print("Management account already exists.")
            return

        admin = User(
            username=ADMIN_EMAIL,
            full_name="College Management",
            email=ADMIN_EMAIL,
            password_hash=hash_password(ADMIN_PASSWORD),
            role=Role.management,
            department_id=None,
            is_active=True,
            must_change_password=False,
        )

        session.add(admin)
        session.commit()

        print("Management account created successfully.")
        print(f"Username: {ADMIN_EMAIL}")
        print(f"Password: {ADMIN_PASSWORD}")


if __name__ == "__main__":
    create_admin()
