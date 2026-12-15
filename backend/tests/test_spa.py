"""The API process can serve the built React app (desktop mode) without weakening the API."""
import pytest
from fastapi.testclient import TestClient

from backend.app.config import Settings
from backend.app.main import create_app

CSP_MARK = "default-src 'self'"


@pytest.fixture
def dist(tmp_path):
    d = tmp_path / "dist"
    (d / "assets").mkdir(parents=True)
    (d / "index.html").write_text("<!doctype html><title>DiskWise</title><div id=root></div>")
    (d / "assets" / "app.js").write_text("console.log('app')")
    (d / "favicon.svg").write_text("<svg/>")
    (tmp_path / "secret.txt").write_text("TOP-SECRET")
    return d


def make(tmp_path, dist=None, **kw):
    s = Settings(database_url=f"sqlite:///{tmp_path/'t.db'}", storage_dir=tmp_path / "store", cors_origins=("http://127.0.0.1:5555",),
                 auth_secret_key="test-secret-key-at-least-32-characters-long", frontend_dist=str(dist) if dist else "", **kw)
    return TestClient(create_app(s))


def test_root_and_deep_links_return_the_app_with_a_content_security_policy(tmp_path, dist):
    with make(tmp_path, dist) as c:
        for path in ("/", "/datasets/3", "/images/7/profile"):          # client-side routes must survive a reload
            r = c.get(path)
            assert r.status_code == 200 and "<div id=root>" in r.text, path
            assert CSP_MARK in r.headers["content-security-policy"] and r.headers["cache-control"] == "no-cache"


def test_built_assets_and_root_files_are_served_as_they_are(tmp_path, dist):
    with make(tmp_path, dist) as c:
        assert c.get("/assets/app.js").text == "console.log('app')"
        assert c.get("/favicon.svg").text == "<svg/>"


def test_api_routes_still_win_and_unknown_api_paths_stay_json_404s(tmp_path, dist):
    with make(tmp_path, dist) as c:
        assert c.get("/api/health").json()["status"] == "ok"
        r = c.get("/api/does-not-exist")
        assert r.status_code == 404 and r.json() == {"detail": "Not Found"}
        assert c.get("/api").status_code == 404
        assert "content-security-policy" in c.get("/api/health").headers and CSP_MARK not in c.get("/api/health").headers["content-security-policy"]


@pytest.mark.parametrize("path", ["/../secret.txt", "/%2e%2e/secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt", "/%2e%2e%2fsecret.txt"])
def test_files_outside_the_build_folder_are_never_served(tmp_path, dist, path):
    with make(tmp_path, dist) as c:
        assert "TOP-SECRET" not in c.get(path).text


def test_without_a_build_folder_nothing_changes(tmp_path):
    with make(tmp_path) as c:
        assert c.get("/").status_code == 404 and c.get("/api/health").status_code == 200


def test_a_missing_index_fails_fast_with_instructions(tmp_path):
    empty = tmp_path / "empty"
    empty.mkdir()
    with pytest.raises(ValueError, match="npm run build:app"):
        make(tmp_path, empty)


def test_mutating_requests_from_the_app_origin_are_accepted_and_others_refused(tmp_path, dist):
    with make(tmp_path, dist) as c:
        body = {"email": "a@example.org", "password": "correct-horse-battery-1"}
        assert c.post("/api/auth/register", json=body, headers={"Origin": "http://127.0.0.1:5555"}).status_code == 201
        assert c.post("/api/auth/login", json=body, headers={"Origin": "http://evil.example"}).status_code == 403
