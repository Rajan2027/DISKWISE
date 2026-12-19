"""One-time recovery codes: how a researcher who forgot their password gets back in without an email server.

A code looks like ``7K3QM-X9P2D`` (10 characters from an alphabet without look-alike letters, about 50 bits). Only a salted
hash is stored, so a copy of the database does not reveal usable codes. Each code works once.
"""
from __future__ import annotations

import base64
import hashlib
import secrets
from datetime import datetime
from functools import lru_cache

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import RecoveryCode
from .security import utcnow, verify_password

CODE_COUNT = 10
CODE_LENGTH = 10
ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"         # Crockford base32: no I, L, O or U
# The codes are long random values, so a moderate work factor is enough; it also keeps registration quick (10 hashes).
ITERATIONS = 60_000


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def hash_code(code: str) -> str:
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", normalize(code).encode("utf-8"), salt, ITERATIONS)
    return f"pbkdf2_sha256${ITERATIONS}${_b64(salt)}${_b64(digest)}"          # same format verify_password reads


def new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(CODE_LENGTH))
    return f"{raw[:5]}-{raw[5:]}"


def normalize(code: str) -> str:
    """Accept what people really type: lower case, spaces, a missing dash, and O/I/L for 0/1."""
    cleaned = "".join(ch for ch in code.upper() if ch.isalnum())
    return cleaned.translate(str.maketrans({"O": "0", "I": "1", "L": "1"}))


@lru_cache(maxsize=1)
def _dummy_hash() -> str:
    return hash_code("0000000000")


def burn_time(checks: int = CODE_COUNT) -> None:
    """Spend about the time of real checks, so an unknown email is not distinguishable by how fast the answer comes."""
    for _ in range(checks):
        verify_password("0000000000", _dummy_hash())


def issue_codes(db: Session, user_id: int) -> list[str]:
    """Replace every code of this user with a fresh set. The plain codes are returned once and never stored."""
    db.query(RecoveryCode).filter(RecoveryCode.user_id == user_id).delete(synchronize_session=False)
    codes = [new_code() for _ in range(CODE_COUNT)]
    for code in codes:
        db.add(RecoveryCode(user_id=user_id, code_hash=hash_code(code)))
    return codes


def find_unused(db: Session, user_id: int, code: str) -> RecoveryCode | None:
    """The user's unused code matching ``code``, or None. Always does the same amount of work."""
    candidate = normalize(code)
    rows = db.scalars(select(RecoveryCode).where(RecoveryCode.user_id == user_id, RecoveryCode.used_at.is_(None))).all()
    match = None
    for row in rows:
        if verify_password(candidate, row.code_hash) and match is None:
            match = row
    burn_time(max(0, CODE_COUNT - len(rows)))
    return match


def remaining(db: Session, user_id: int) -> int:
    return len(db.scalars(select(RecoveryCode.id).where(RecoveryCode.user_id == user_id, RecoveryCode.used_at.is_(None))).all())


def last_generated(db: Session, user_id: int) -> datetime | None:
    return db.scalar(select(RecoveryCode.created_at).where(RecoveryCode.user_id == user_id).order_by(RecoveryCode.id.desc()).limit(1))
