"""Operator tool: set a new password for an account that has no usable recovery code.

Run it from the project root, on the machine that holds the database (for the hosted site, in the Render shell):

    python -m backend.app.reset_password someone@example.org

It uses the same DISKWISE_DATABASE_URL as the server, asks for the new password without showing it, signs the account out
everywhere, and writes an audit entry. It never prints or stores the password anywhere else.
"""
from __future__ import annotations

import argparse
import getpass
import sys
from datetime import timezone

from sqlalchemy import select

from .config import Settings
from .database import make_engine, make_session_factory
from .models import AuditEvent, AuthSession, User
from .security import hash_password, utcnow

MIN_PASSWORD = 12


def reset(db, email: str, new_password: str) -> int:
    """Set the password and sign the account out everywhere. Returns how many sessions were ended."""
    user = db.scalar(select(User).where(User.email == email.strip().lower()))
    if user is None:
        raise LookupError("No account with that email address.")
    if len(new_password) < MIN_PASSWORD:
        raise ValueError(f"The password must be at least {MIN_PASSWORD} characters.")
    now = utcnow().astimezone(timezone.utc)
    user.password_hash = hash_password(new_password)
    user.failed_login_attempts = 0
    user.locked_until = None
    sessions = db.scalars(select(AuthSession).where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))).all()
    for row in sessions:
        row.revoked_at = now
    db.add(AuditEvent(user_id=user.id, action="auth.password_reset_by_operator", detail={"sessions_signed_out": len(sessions)}))
    db.commit()
    return len(sessions)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Set a new password for a DiskWise account.")
    parser.add_argument("email", help="the account's email address")
    args = parser.parse_args(argv)
    first = getpass.getpass("New password: ")
    if first != getpass.getpass("Repeat the new password: "):
        print("The two passwords do not match. Nothing was changed.", file=sys.stderr)
        return 1
    engine = make_engine(Settings().database_url)
    with make_session_factory(engine)() as db:
        try:
            ended = reset(db, args.email, first)
        except (LookupError, ValueError) as exc:
            print(str(exc), file=sys.stderr)
            return 1
    print(f"Password changed. {ended} signed-in session(s) ended. The researcher can now sign in with the new password.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
