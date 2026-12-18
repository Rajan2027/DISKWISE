from sqlalchemy import select

from backend.app.models import AuditEvent, AuthSession, Image, User


def test_data_api_requires_authentication(client):
    client.post("/api/auth/logout")
    assert client.get("/api/datasets").status_code == 401
    assert client.get("/api/health").status_code == 200


def test_registration_login_refresh_rotation_and_logout(client):
    client.post("/api/auth/logout")
    bad = client.post("/api/auth/register", json={"email": "bad-email", "password": "correct-horse-battery-1"})
    assert bad.status_code == 422
    short = client.post("/api/auth/register", json={"email": "short@example.org", "password": "short"})
    assert short.status_code == 422
    registered = client.post("/api/auth/register", json={"email": "auth@example.org", "password": "correct-horse-battery-1"})
    assert registered.status_code == 201
    assert registered.json()["role"] == "researcher"
    assert client.post("/api/auth/register", json={"email": "auth@example.org", "password": "correct-horse-battery-1"}).status_code == 409
    old_refresh = client.cookies.get("diskwise_refresh")
    assert old_refresh
    assert client.get("/api/auth/me").status_code == 200
    stolen_access = client.cookies.get("diskwise_access")
    client.post("/api/auth/logout")
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": f"Bearer {stolen_access}"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "auth@example.org", "password": "wrong-password"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "auth@example.org", "password": "correct-horse-battery-1"}).status_code == 200
    old_refresh = client.cookies.get("diskwise_refresh")
    assert client.post("/api/auth/refresh").status_code == 200
    rotated_refresh = client.cookies.get("diskwise_refresh")
    assert rotated_refresh != old_refresh
    client.cookies.clear()                      # a jar holding both tokens may send the new one; send only the stale one
    client.cookies.set("diskwise_refresh", old_refresh, path="/api/auth")
    assert client.post("/api/auth/refresh").status_code == 401  # old refresh token is single-use
    client.cookies.clear()
    client.cookies.set("diskwise_refresh", rotated_refresh, path="/api/auth")
    assert client.post("/api/auth/logout").status_code == 204
    assert client.get("/api/datasets").status_code == 401


def test_researcher_dataset_isolation_and_admin_permissions(client):
    first_dataset = client.post("/api/datasets", json={"name": "private-to-first"}).json()["id"]
    with client.app.state.session_factory() as db:
        image = Image(owner_id=client.user_id, dataset_id=first_dataset, original_filename="private.fits",
                      storage_key="a" * 32, sha256="b" * 64, size_bytes=128, height=8, width=8,
                      original_shape=[8, 8], layer_used=0, meta={}, warnings=[])
        db.add(image); db.commit(); image_id = image.id
    job = client.post("/api/preprocessing/run", json={"dataset_id": first_dataset}).json()
    client.post("/api/auth/logout")
    second = client.post("/api/auth/register", json={"email": "second@example.org", "password": "correct-horse-battery-2"})
    assert second.status_code == 201
    # Identical dataset names are allowed in different private workspaces.
    assert client.post("/api/datasets", json={"name": "private-to-first"}).status_code == 201
    assert client.get("/api/datasets").json()["total"] == 1
    assert client.get(f"/api/datasets/{first_dataset}").status_code == 404
    assert client.get(f"/api/images/{image_id}").status_code == 404
    assert client.get("/api/jobs").json()["total"] == 0
    assert client.get(f"/api/jobs/{job['id']}").status_code == 404
    assert client.get("/api/auth/admin/users").status_code == 403

    with client.app.state.session_factory() as db:
        admin = db.scalar(select(User).where(User.email == "second@example.org"))
        admin.role = "admin"
        db.commit()
    # The access token contains the user ID; role is loaded from the database per request.
    assert client.get("/api/auth/admin/users").status_code == 200
    assert client.patch("/api/auth/admin/users/1/status", params={"active": False}).status_code == 200
    with client.app.state.session_factory() as db:
        assert db.scalar(select(AuditEvent).where(AuditEvent.action == "admin.user_status_changed")) is not None
        assert db.scalar(select(AuthSession).where(AuthSession.user_id == 1, AuthSession.revoked_at.is_(None))) is None


def test_cross_origin_mutation_is_rejected(client):
    response = client.post("/api/auth/register", headers={"Origin": "https://attacker.example"},
                           json={"email": "blocked@example.org", "password": "correct-horse-battery-1"})
    assert response.status_code == 403


def test_account_lockout_after_repeated_failures(client):
    client.post("/api/auth/logout")
    assert client.post("/api/auth/register", json={"email": "lock@example.org", "password": "correct-horse-battery-1"}).status_code == 201
    client.post("/api/auth/logout")
    for _ in range(5):
        assert client.post("/api/auth/login", json={"email": "lock@example.org", "password": "incorrect-password"}).status_code == 401
    assert client.post("/api/auth/login", json={"email": "lock@example.org", "password": "correct-horse-battery-1"}).status_code == 429


def test_session_management_and_private_audit_feed(client):
    client.post("/api/auth/logout")
    registered = client.post("/api/auth/register", json={
        "email": "session-owner@example.org", "password": "correct-horse-battery-3"
    })
    assert registered.status_code == 201
    sessions = client.get("/api/auth/sessions")
    assert sessions.status_code == 200 and len(sessions.json()) == 1
    current = sessions.json()[0]
    assert current["current"] is True and "refresh_token" not in current
    events = client.get("/api/auth/audit-events")
    assert events.status_code == 200
    assert any(e["action"] == "account.registered" for e in events.json()["items"])
    assert client.delete(f"/api/auth/sessions/{current['id']}").status_code == 204
    assert client.get("/api/auth/me").status_code == 401


# --- Staying signed in across app restarts (desktop app: close the window, open it again) -------------------------

def _only_refresh_cookie(client, value):
    """What a freshly relaunched app has: the stored refresh cookie, with the short-lived access cookie long gone."""
    client.cookies.clear()
    client.cookies.set("diskwise_refresh", value, path="/api/auth")


def test_sign_in_is_saved_in_a_persistent_http_only_cookie(client):
    client.post("/api/auth/logout")
    response = client.post("/api/auth/register", json={"email": "keep@example.org", "password": "correct-horse-battery-1"})
    headers = {h.split("=", 1)[0]: h for h in response.headers.get_list("set-cookie")}
    refresh_header = headers["diskwise_refresh"].lower()
    assert "httponly" in refresh_header
    assert "path=/api/auth" in refresh_header                     # sent only to the auth endpoints, never to data routes
    max_age = int(refresh_header.split("max-age=")[1].split(";")[0])
    assert max_age >= 7 * 86400                                    # a session cookie (no Max-Age) would vanish on exit
    assert "httponly" in headers["diskwise_access"].lower()


def test_reopening_the_app_restores_the_session_and_refreshes_silently(client):
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"email": "back@example.org", "password": "correct-horse-battery-1"})
    _only_refresh_cookie(client, client.cookies.get("diskwise_refresh"))        # app closed, access token expired
    assert client.get("/api/auth/me").status_code == 401                         # nothing usable without a refresh
    renewed = client.post("/api/auth/refresh")                                   # what the interface does at launch
    assert renewed.status_code == 200 and renewed.json()["email"] == "back@example.org"
    assert client.get("/api/auth/me").status_code == 200
    assert client.get("/api/datasets").status_code == 200                        # the dashboard's data loads without a password


def test_signing_in_again_is_needed_only_after_logout_revocation_or_expiry(client):
    from datetime import timedelta
    from backend.app.security import hash_refresh_token, utcnow
    password = "correct-horse-battery-1"
    client.post("/api/auth/logout")
    client.post("/api/auth/register", json={"email": "again@example.org", "password": password})

    def new_session():
        client.cookies.clear()                                  # start from a clean jar, like a fresh launch
        assert client.post("/api/auth/login", json={"email": "again@example.org", "password": password}).status_code == 200
        return client.cookies.get("diskwise_refresh")

    def edit_session(refresh_value, **changes):
        with client.app.state.session_factory() as db:
            row = db.scalar(select(AuthSession).where(AuthSession.refresh_token_hash == hash_refresh_token(refresh_value)))
            for name, value in changes.items():
                setattr(row, name, value)
            db.commit()

    # 1. an explicit logout ends the session for good
    token = new_session()
    client.post("/api/auth/logout")
    _only_refresh_cookie(client, token)
    assert client.post("/api/auth/refresh").status_code == 401

    # 2. a session revoked elsewhere (e.g. from the sessions list) is not restored
    token = new_session()
    edit_session(token, revoked_at=utcnow())
    _only_refresh_cookie(client, token)
    assert client.post("/api/auth/refresh").status_code == 401

    # 3. an expired refresh token is not restored
    token = new_session()
    edit_session(token, expires_at=utcnow() - timedelta(minutes=1))
    _only_refresh_cookie(client, token)
    assert client.post("/api/auth/refresh").status_code == 401

    # 4. sliding refresh cannot extend a session beyond its absolute maximum lifetime
    token = new_session()
    edit_session(token, created_at=utcnow() - timedelta(days=client.app.state.settings.auth_session_max_days + 1))
    _only_refresh_cookie(client, token)
    assert client.post("/api/auth/refresh").status_code == 401

    # ...while a healthy session keeps working through repeated silent refreshes
    token = new_session()
    _only_refresh_cookie(client, token)
    for _ in range(3):
        assert client.post("/api/auth/refresh").status_code == 200
    assert client.get("/api/auth/me").status_code == 200
