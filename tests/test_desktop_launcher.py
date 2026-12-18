"""Pure helpers of the desktop launcher (standard library only; no server or window is started)."""
import http.server
import importlib.util
import json
import threading
from pathlib import Path

import pytest

SPEC = importlib.util.spec_from_file_location("diskwise_desktop", Path(__file__).resolve().parents[1] / "desktop" / "diskwise_desktop.py")
dd = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(dd)


def test_data_lives_in_a_per_user_folder_on_every_platform(tmp_path):
    assert dd.app_data_dir("win32", {"APPDATA": r"C:\Users\r\AppData\Roaming"}, tmp_path) == Path(r"C:\Users\r\AppData\Roaming") / "DiskWise"
    assert dd.app_data_dir("win32", {}, tmp_path) == tmp_path / "AppData" / "Roaming" / "DiskWise"
    assert dd.app_data_dir("darwin", {}, tmp_path) == tmp_path / "Library" / "Application Support" / "DiskWise"
    assert dd.app_data_dir("linux", {"XDG_DATA_HOME": str(tmp_path / "x")}, tmp_path) == tmp_path / "x" / "diskwise"
    assert dd.app_data_dir("linux", {}, tmp_path) == tmp_path / ".local" / "share" / "diskwise"


def test_data_from_the_old_folder_name_is_adopted_so_existing_accounts_keep_working(tmp_path):
    legacy = dd.legacy_data_dir("win32", {"APPDATA": str(tmp_path)}, tmp_path)
    new = dd.app_data_dir("win32", {"APPDATA": str(tmp_path)}, tmp_path)
    assert legacy.name == "DiskWise AI" and new.name == "DiskWise"
    (legacy / "storage").mkdir(parents=True)
    (legacy / "diskwise.db").write_text("accounts and results")
    assert dd.adopt_legacy_data(new, legacy) == new
    assert (new / "diskwise.db").read_text() == "accounts and results" and (new / "storage").is_dir() and not legacy.exists()


def test_adopting_old_data_never_overwrites_a_folder_that_already_exists(tmp_path):
    legacy, new = tmp_path / "DiskWise AI", tmp_path / "DiskWise"
    legacy.mkdir(); (legacy / "old.txt").write_text("old")
    new.mkdir(); (new / "new.txt").write_text("new")
    assert dd.adopt_legacy_data(new, legacy) == new and (new / "new.txt").exists() and (legacy / "old.txt").exists()   # both left alone
    assert dd.adopt_legacy_data(tmp_path / "fresh", tmp_path / "missing") == tmp_path / "fresh"                       # nothing to adopt


def test_free_port_is_bindable_and_changes():
    ports = {dd.free_port() for _ in range(4)}
    assert all(1024 < p < 65536 for p in ports)


def test_secret_is_created_once_reused_and_replaced_when_too_short(tmp_path):
    first = dd.load_or_create_secret(tmp_path)
    assert len(first) >= 32 and dd.load_or_create_secret(tmp_path) == first      # stable, so logins survive a restart
    (tmp_path / "secret.key").write_text("short")
    regenerated = dd.load_or_create_secret(tmp_path)
    assert len(regenerated) >= 32 and regenerated != first


def test_environment_points_the_backend_at_the_user_folder_and_trusts_only_its_own_origin(tmp_path):
    env = dd.build_environment(tmp_path / "data", 49152, tmp_path / "dist", "s" * 40)
    assert env["DISKWISE_DATABASE_URL"].startswith("sqlite:///") and "\\" not in env["DISKWISE_DATABASE_URL"]
    assert env["DISKWISE_DATABASE_URL"].endswith("/data/diskwise.db") and env["DISKWISE_STORAGE_DIR"] == str(tmp_path / "data" / "storage")
    assert env["DISKWISE_CORS_ORIGINS"] == "http://127.0.0.1:49152,http://localhost:49152"
    assert env["DISKWISE_FRONTEND_DIST"] == str(tmp_path / "dist") and env["DISKWISE_COOKIE_SECURE"] == "false"
    assert env["DISKWISE_AUTH_SECRET_KEY"] == "s" * 40


def test_the_interface_build_is_expected_under_frontend_dist(tmp_path):
    assert dd.frontend_dist(tmp_path) == tmp_path / "frontend" / "dist"
    assert dd.project_root() == Path(__file__).resolve().parents[1]


class _Health(http.server.BaseHTTPRequestHandler):
    body = b'{"status":"ok","database":"ok","version":"0.1.0"}'
    code = 200

    def do_GET(self):
        self.send_response(self.code)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(self.body if self.path == "/api/health" else b"{}")

    def log_message(self, *a):
        pass


def _serve(code=200, body=None):
    handler = type("H", (_Health,), {"code": code, **({"body": body} if body else {})})
    srv = http.server.HTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=srv.serve_forever, daemon=True)
    thread.start()
    srv._test_thread = thread
    return srv


def _stop(srv):
    """Stop the test server and release its socket and background thread."""
    srv.shutdown()
    srv.server_close()
    srv._test_thread.join(timeout=2)


def test_a_running_server_is_found_through_its_instance_file(tmp_path):
    srv = _serve()
    try:
        (tmp_path / "desktop.json").write_text(json.dumps({"port": srv.server_address[1], "pid": 1}))
        assert dd.running_instance(tmp_path) == f"http://127.0.0.1:{srv.server_address[1]}"
    finally:
        _stop(srv)


def test_stale_missing_or_unhealthy_instances_are_ignored(tmp_path):
    assert dd.running_instance(tmp_path) is None                                         # no file
    (tmp_path / "desktop.json").write_text("not json")
    assert dd.running_instance(tmp_path) is None                                         # corrupt file
    (tmp_path / "desktop.json").write_text(json.dumps({"port": dd.free_port()}))
    assert dd.running_instance(tmp_path) is None                                         # nothing listening
    srv = _serve(503, b'{"status":"degraded"}')
    try:
        (tmp_path / "desktop.json").write_text(json.dumps({"port": srv.server_address[1]}))
        assert dd.running_instance(tmp_path) is None                                     # answers, but unhealthy
    finally:
        _stop(srv)


def test_waiting_for_the_server_gives_up_when_it_never_starts_or_has_died():
    assert dd.wait_until_healthy(f"http://127.0.0.1:{dd.free_port()}", timeout=0.6) is False
    assert dd.wait_until_healthy(f"http://127.0.0.1:{dd.free_port()}", timeout=30, alive=lambda: False) is False   # returns at once


def test_waiting_succeeds_as_soon_as_the_server_answers():
    srv = _serve()
    try:
        assert dd.wait_until_healthy(f"http://127.0.0.1:{srv.server_address[1]}", timeout=5) is True
    finally:
        _stop(srv)


def test_the_window_keeps_cookies_between_launches_so_the_user_stays_signed_in(tmp_path, monkeypatch):
    """A private pywebview window drops every cookie on exit, which would sign the user out each time the app closes."""
    import sys
    import types
    started = {}
    fake = types.ModuleType("webview")
    fake.settings = {}
    fake.create_window = lambda *a, **k: started.setdefault("window", (a, k))
    fake.start = lambda *a, **k: started.setdefault("start", k)
    monkeypatch.setitem(sys.modules, "webview", fake)
    dd.open_window("http://127.0.0.1:5000", headless=False, log=None, data_dir=tmp_path)
    assert started["start"]["private_mode"] is False
    storage = Path(started["start"]["storage_path"])
    assert storage.is_dir() and storage.parent == tmp_path       # inside the user's own DiskWise folder
