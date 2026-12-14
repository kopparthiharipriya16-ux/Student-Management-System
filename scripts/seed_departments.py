"""Add a few branches so the public registration form has real choices.

Safe to re-run: branches are inserted only when their code is not present.
"""
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from sqlmodel import Session, select

from app.database import create_db_and_tables, engine
from app.models.aca import Department

DEPARTMENTS = (
    ("CSE", "Computer Science & Engineering"),
    ("ECE", "Electronics & Communication Engineering"),
    ("EEE", "Electrical & Electronics Engineering"),
    ("MECH", "Mechanical Engineering"),
    ("CIVIL", "Civil Engineering"),
)


def main() -> None:
    create_db_and_tables()
    with Session(engine) as session:
        added = 0
        for code, name in DEPARTMENTS:
            existing = session.exec(
                select(Department).where(Department.code == code)
            ).first()
            if existing:
                continue
            session.add(Department(code=code, name=name))
            added += 1
        session.commit()
        print(f"Branches ready ({added} added).")


if __name__ == "__main__":
    main()
