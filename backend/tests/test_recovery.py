"""Forgotten-password recovery with one-time codes (no email server needed)."""
from __future__ import annotations

from datetime import timedelta

import pytest
from sqlalchemy import select

from backend.app import recovery
from backend.app.models import AuditEvent, RecoveryCode, User
from backend.app.security import utcnow

PASSWORD = "correct-horse-battery-1"
NEW_PASSWORD = "a-brand-new-password-2"


def sign_up(client, email="forgetful@example.org"):
    client.cookies.clear()
    response = client.post("/api/auth/register", json={"email": email, "password": PASSWORD})
    assert response.status_code == 201, response.text
    return response.json()


def reset(client, email, code, password=NEW_PASSWORD):
    client.cookies.clear()
    return client.post("/api/auth/password-reset", json={"email": email, "recovery_code": code, "new_password": password})


def test_registration_returns_ten_one_time_codes_and_stores_only_hashes(client):
    body = sign_up(client)
    codes = body["recovery_codes"]
    assert len(codes) == 10 and len(set(codes)) == 10
    assert all(len(c) == 11 and c[5] == "-" for c in codes)                       # 7K3QM-X9P2D
    with client.app.state.session_factory() as db:
        rows = db.scalars(select(RecoveryCode).where(RecoveryCode.user_id == body["id"])).all()
        assert len(rows) == 10 and all(r.used_at is None for r in rows)
        stored = " ".join(r.code_hash for r in rows)
    assert not any(c.replace("-", "") in stored for c in codes)                  # no plain code is kept anywhere


def test_a_recovery_code_sets_a_new_password_once_and_signs_everything_out(client):
    body = sign_up(client)
    code = body["recovery_codes"][0]
    first_session = client.cookies.get("diskwise_refresh")
    ok = reset(client, "forgetful@example.org", code)
    assert ok.status_code == 200 and ok.json()["recovery_codes_left"] == 9
    # the old password no longer works, the new one does
    assert client.post("/api/auth/login", json={"email": "forgetful@example.org", "password": PASSWORD}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "forgetful@example.org", "password": NEW_PASSWORD}).status_code == 200
    # the session that existed before the reset was ended
    client.cookies.clear()
    client.cookies.set("diskwise_refresh", first_session, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401
    # a code works only once
    assert reset(client, "forgetful@example.org", code, "yet-another-password-3").status_code == 400


def test_codes_are_forgiving_about_how_people_type_them(client):
    code = sign_up(client)["recovery_codes"][3]
    typed = " " + code.lower().replace("-", " ") + " "
    assert reset(client, "forgetful@example.org", typed).status_code == 200


def test_wrong_email_or_code_gets_the_same_answer_so_accounts_are_not_revealed(client):
    code = sign_up(client)["recovery_codes"][0]
    wrong_code = reset(client, "forgetful@example.org", "AAAAA-AAAAA")
    unknown = reset(client, "nobody@example.org", code)
    assert wrong_code.status_code == unknown.status_code == 400
    assert wrong_code.json() == unknown.json()
    # a code from one account never works on another
    other = sign_up(client, "other@example.org")["recovery_codes"][0]
    assert reset(client, "forgetful@example.org", other).status_code == 400


def test_guessing_codes_locks_the_account_for_a_while(client):
    code = sign_up(client)["recovery_codes"][0]
    for _ in range(5):
        client.app.state.auth_rate_buckets.clear()                               # isolate the account lock from the IP limit
        assert reset(client, "forgetful@example.org", "BBBBB-BBBBB").status_code == 400
    client.app.state.auth_rate_buckets.clear()
    locked = reset(client, "forgetful@example.org", code)                        # even the right code waits for the lock
    assert locked.status_code == 429


def test_the_new_password_must_be_long_enough(client):
    code = sign_up(client)["recovery_codes"][0]
    assert reset(client, "forgetful@example.org", code, "short").status_code == 422
    assert reset(client, "forgetful@example.org", code).status_code == 200        # the code was not used up by the mistake


def test_signed_in_researchers_can_see_and_regenerate_their_codes(client):
    status = client.get("/api/auth/recovery-codes").json()
    assert status["remaining"] == 10 and status["total"] == 10
    assert client.post("/api/auth/recovery-codes", json={"password": "wrong password"}).status_code == 403
    first_set = client.post("/api/auth/recovery-codes", json={"password": PASSWORD}).json()["recovery_codes"]
    second_set = client.post("/api/auth/recovery-codes", json={"password": PASSWORD}).json()["recovery_codes"]
    assert len(first_set) == len(second_set) == 10 and not set(first_set) & set(second_set)
    assert client.get("/api/auth/recovery-codes").json()["remaining"] == 10
    email = "researcher@example.org"
    client.app.state.auth_rate_buckets.clear()
    assert reset(client, email, first_set[0]).status_code == 400                  # a replaced set stops working
    assert reset(client, email, second_set[0]).status_code == 200


def test_accounts_created_before_this_feature_start_with_no_codes_until_they_make_some(client):
    with client.app.state.session_factory() as db:
        db.query(RecoveryCode).delete()
        db.commit()
    assert client.get("/api/auth/recovery-codes").json()["remaining"] == 0
    fresh = client.post("/api/auth/recovery-codes", json={"password": PASSWORD}).json()["recovery_codes"]
    assert len(fresh) == 10 and client.get("/api/auth/recovery-codes").json()["remaining"] == 10


def test_resets_are_recorded_in_the_security_log_without_secrets(client):
    code = sign_up(client)["recovery_codes"][0]
    reset(client, "forgetful@example.org", "CCCCC-CCCCC")
    client.app.state.auth_rate_buckets.clear()
    reset(client, "forgetful@example.org", code)
    with client.app.state.session_factory() as db:
        events = db.scalars(select(AuditEvent).order_by(AuditEvent.id)).all()
    actions = [e.action for e in events]
    assert "auth.password_reset_failed" in actions and "auth.password_reset" in actions
    assert code not in str([e.detail for e in events]) and NEW_PASSWORD not in str([e.detail for e in events])


def test_a_disabled_account_cannot_be_reset(client):
    body = sign_up(client)
    with client.app.state.session_factory() as db:
        db.get(User, body["id"]).is_active = False
        db.commit()
    assert reset(client, "forgetful@example.org", body["recovery_codes"][0]).status_code == 400


def test_code_normalising_helpers():
    assert recovery.normalize("7k3qm-x9p2d") == "7K3QMX9P2D"
    assert recovery.normalize("OIL0-1") == "0110" + "1"
    assert len({recovery.new_code() for _ in range(200)}) == 200


def test_operator_reset_tool_changes_the_password_and_ends_sessions(client):
    from backend.app.reset_password import reset as operator_reset
    sign_up(client, "operator@example.org")
    with client.app.state.session_factory() as db:
        ended = operator_reset(db, "Operator@Example.org", "operator-chosen-password-4")
        assert ended >= 1
        with pytest.raises(LookupError):
            operator_reset(db, "missing@example.org", "operator-chosen-password-4")
        with pytest.raises(ValueError):
            operator_reset(db, "operator@example.org", "short")
    client.cookies.clear()
    assert client.post("/api/auth/login", json={"email": "operator@example.org", "password": "operator-chosen-password-4"}).status_code == 200
