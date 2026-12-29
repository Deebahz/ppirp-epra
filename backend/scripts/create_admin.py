"""Create an initial administrator or reviewer using a scrypt password hash."""
import getpass
import sys
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
load_dotenv(Path(__file__).resolve().parents[1] / ".env")
from app.database import SessionLocal
from app.models import AdminUser
from app.security import hash_password


def main():
    email = input("Admin email: ").strip().lower()
    role = input("Role (administrator/data_reviewer/system_operator): ").strip()
    if role not in {"administrator", "data_reviewer", "system_operator"}:
        raise SystemExit("Invalid role.")
    password = getpass.getpass("Password (minimum 14 characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if len(password) < 14 or password != confirm:
        raise SystemExit("Passwords must match and be at least 14 characters.")
    with SessionLocal.begin() as session:
        if session.scalar(select(AdminUser).where(AdminUser.email == email)):
            raise SystemExit("That email already exists.")
        session.add(AdminUser(email=email, role=role, password_hash=hash_password(password)))
    print(f"Created {role} account for {email}.")


if __name__ == "__main__":
    main()
