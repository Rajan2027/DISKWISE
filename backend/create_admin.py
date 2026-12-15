"""Create an administrator interactively: python -m backend.create_admin"""
from __future__ import annotations

import getpass

from sqlalchemy import select

from .app.config import Settings
from .app.database import make_engine, make_session_factory
from .app.models import User
from .app.security import hash_password


def main() -> None:
    settings = Settings()
    engine = make_engine(settings.database_url)
    # Apply `alembic upgrade head` before running this bootstrap command.
    sessions = make_session_factory(engine)
    email = input("Administrator email: ").strip().lower()
    password = getpass.getpass("Password (minimum 12 characters): ")
    confirm = getpass.getpass("Confirm password: ")
    if len(password) < 12 or password != confirm:
        raise SystemExit("Password must be at least 12 characters and both entries must match.")
    with sessions() as db:
        user = db.scalar(select(User).where(User.email == email))
        if user:
            user.role = "admin"
            user.password_hash = hash_password(password)
            user.is_active = True
        else:
            db.add(User(email=email, password_hash=hash_password(password), role="admin"))
        db.commit()
    print(f"Administrator account ready: {email}")


if __name__ == "__main__":
    main()
