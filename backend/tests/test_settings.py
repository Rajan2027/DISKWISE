"""Per-researcher default settings and the change-password endpoint."""
from fastapi.testclient import TestClient

EMAIL, PASSWORD = "researcher@example.org", "correct-horse-battery-1"


def actions(client):
    return [e["action"] for e in client.get("/api/auth/audit-events").json()["items"]]


def test_defaults_are_returned_until_something_is_saved(client):
    body = client.get("/api/settings").json()
    assert body["customized"] is False and body["updated_at"] is None
    p = body["preferences"]
    assert p["training"]["validation_fraction"] == 0.2 and p["training"]["epochs"] == 80       # a validation split by default
    assert p["preprocessing"] == {"preset": "legacy", "target_size": 128, "fits_plane": 0}
    assert p["viewer"] == {"scaling": "percentile", "colormap": "inferno"}
    assert p["clustering"]["seed"] == 42 and p["clustering"]["stability_check"] is False


def test_saved_settings_are_returned_and_the_audit_trail_names_only_what_changed(client):
    prefs = client.get("/api/settings").json()["preferences"]
    prefs["training"]["epochs"] = 25
    prefs["viewer"]["colormap"] = "viridis"
    r = client.put("/api/settings", json=prefs)
    assert r.status_code == 200 and r.json()["customized"] is True and r.json()["updated_at"]
    again = client.get("/api/settings").json()["preferences"]
    assert again["training"]["epochs"] == 25 and again["viewer"]["colormap"] == "viridis"
    event = next(e for e in client.get("/api/auth/audit-events").json()["items"] if e["action"] == "settings.updated")
    assert event["detail"] == {"changed": ["training.epochs", "viewer.colormap"]}                # keys only, never values


def test_invalid_settings_are_rejected_and_nothing_is_stored(client):
    prefs = client.get("/api/settings").json()["preferences"]
    for path, value in [(("training", "epochs"), 0), (("training", "validation_fraction"), 0.9), (("training", "learning_rate"), 0),
                        (("preprocessing", "target_size"), 100), (("preprocessing", "fits_plane"), 99), (("viewer", "colormap"), "rainbow"),
                        (("clustering", "umap_components"), 4)]:
        bad = {k: dict(v) for k, v in prefs.items()}
        bad[path[0]][path[1]] = value
        assert client.put("/api/settings", json=bad).status_code == 422, path
    assert client.put("/api/settings", json={**prefs, "surprise": 1}).status_code == 422             # unknown section
    assert client.put("/api/settings", json={**prefs, "viewer": {**prefs["viewer"], "x": 1}}).status_code == 422   # unknown key
    assert client.get("/api/settings").json()["customized"] is False


def test_omitted_sections_fall_back_to_defaults(client):
    client.put("/api/settings", json={"training": {"epochs": 7}})
    p = client.get("/api/settings").json()["preferences"]
    assert p["training"]["epochs"] == 7 and p["training"]["batch_size"] == 32 and p["viewer"]["scaling"] == "percentile"


def test_reset_restores_defaults_and_is_harmless_when_nothing_was_saved(client):
    assert client.delete("/api/settings").json()["customized"] is False
    client.put("/api/settings", json={"training": {"epochs": 7}})
    r = client.delete("/api/settings").json()
    assert r["customized"] is False and r["preferences"]["training"]["epochs"] == 80
    assert client.get("/api/settings").json()["customized"] is False and "settings.reset" in actions(client)


def test_each_researcher_has_their_own_settings_and_login_is_required(client):
    client.put("/api/settings", json={"training": {"epochs": 7}})
    client.post("/api/auth/logout")
    assert client.get("/api/settings").status_code == 401
    assert client.post("/api/auth/register", json={"email": "second@example.org", "password": "correct-horse-battery-2"}).status_code == 201
    assert client.get("/api/settings").json()["customized"] is False                                # not the first researcher's
    client.put("/api/settings", json={"training": {"epochs": 9}})
    client.post("/api/auth/logout")
    assert client.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200
    assert client.get("/api/settings").json()["preferences"]["training"]["epochs"] == 7


# ---- change password ----------------------------------------------------------------------------------------------

def test_wrong_current_password_changes_nothing_and_is_not_mistaken_for_an_expired_session(client):
    r = client.post("/api/auth/change-password", json={"current_password": "not-my-password", "new_password": "a-brand-new-passphrase"})
    assert r.status_code == 403 and r.json()["detail"] == "Current password is incorrect"
    assert client.get("/api/auth/me").status_code == 200                                              # still signed in
    assert "auth.password_change_failed" in actions(client)
    other = TestClient(client.app)
    assert other.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200


def test_new_password_must_be_long_enough_and_different(client):
    assert client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": "short"}).status_code == 422
    r = client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": PASSWORD})
    assert r.status_code == 422 and "different" in r.json()["detail"]


def test_changing_the_password_signs_out_other_sessions_but_not_this_one(client):
    other = TestClient(client.app)
    assert other.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 200
    assert other.get("/api/auth/me").status_code == 200
    new = "a-brand-new-passphrase"
    r = client.post("/api/auth/change-password", json={"current_password": PASSWORD, "new_password": new})
    assert r.status_code == 200 and r.json() == {"sessions_signed_out": 1}
    assert client.get("/api/auth/me").status_code == 200                                              # this session stays
    assert other.get("/api/auth/me").status_code == 401                                               # the other one is gone
    fresh = TestClient(client.app)
    assert fresh.post("/api/auth/login", json={"email": EMAIL, "password": PASSWORD}).status_code == 401
    assert fresh.post("/api/auth/login", json={"email": EMAIL, "password": new}).status_code == 200
    event = next(e for e in client.get("/api/auth/audit-events").json()["items"] if e["action"] == "auth.password_changed")
    assert event["detail"] == {"sessions_signed_out": 1}                                              # no password material recorded


def test_notebook_preset_can_be_saved_as_the_default_and_unknown_presets_are_rejected(client):
    prefs = client.get("/api/settings").json()["preferences"]
    prefs["preprocessing"]["preset"] = "notebook"
    assert client.put("/api/settings", json=prefs).status_code == 200
    assert client.get("/api/settings").json()["preferences"]["preprocessing"]["preset"] == "notebook"
    prefs["preprocessing"]["preset"] = "sideways"
    assert client.put("/api/settings", json=prefs).status_code == 422
