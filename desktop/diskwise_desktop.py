"""DiskWise desktop app.

Starts the backend on a free local port, serves the built interface from the same process and shows it in a
native window (pywebview). If pywebview is unavailable it falls back to a small control window plus your
browser. Everything stays on this computer: the server listens on 127.0.0.1 only.

Data (database, uploaded FITS files, logs, the signing key) lives in a per-user folder, not in the install folder:
    Windows  %APPDATA%\\DiskWise          macOS  ~/Library/Application Support/DiskWise
    Linux    ~/.local/share/diskwise

Run:  python desktop/diskwise_desktop.py [--no-window] [--port N] [--data-dir PATH]
"""
from __future__ import annotations

import argparse
import json
import os
import secrets
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

APP_NAME = "DiskWise"
LEGACY_APP_NAME = "DiskWise AI"                # earlier versions used this name for the data folder
HOST = "127.0.0.1"
MIN_SECRET_LENGTH = 32


# ----------------------------------------------------------------------------- pure helpers (unit-tested)
def _data_dir(win_name: str, linux_name: str, platform: str | None, env: dict | None, home: Path | None) -> Path:
    platform, env, home = platform or sys.platform, os.environ if env is None else env, home or Path.home()
    if platform.startswith("win"):
        return Path(env.get("APPDATA") or home / "AppData" / "Roaming") / win_name
    if platform == "darwin":
        return home / "Library" / "Application Support" / win_name
    return Path(env.get("XDG_DATA_HOME") or home / ".local" / "share") / linux_name


def app_data_dir(platform: str | None = None, env: dict | None = None, home: Path | None = None) -> Path:
    return _data_dir(APP_NAME, "diskwise", platform, env, home)


def legacy_data_dir(platform: str | None = None, env: dict | None = None, home: Path | None = None) -> Path:
    return _data_dir(LEGACY_APP_NAME, "diskwise-ai", platform, env, home)


def adopt_legacy_data(data_dir: Path, legacy: Path) -> Path:
    """Earlier versions kept data in a folder with the old name. Move it to the new name so existing accounts and
    results keep working. Returns the folder to use: the new one, or the old one if it could not be moved."""
    if data_dir.exists() or not legacy.is_dir():
        return data_dir
    try:
        data_dir.parent.mkdir(parents=True, exist_ok=True)
        legacy.rename(data_dir)
        return data_dir
    except OSError:
        return legacy


def project_root() -> Path:
    """Folder that contains backend/, diskwise_core/ and frontend/ (or the bundle folder when frozen)."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))


def frontend_dist(root: Path) -> Path:
    return root / "frontend" / "dist"


def free_port() -> int:
    with socket.socket() as s:
        s.bind((HOST, 0))
        return s.getsockname()[1]


SECRET_FILE = "secret.key"                      # plain text: used off Windows, and written by older versions
PROTECTED_SECRET_FILE = "secret.key.dpapi"      # Windows: encrypted, so only this Windows account can read it
USE_DPAPI = sys.platform == "win32"
_DPAPI_ENTROPY = b"DiskWise sign-in key v1"


def _dpapi(data: bytes, protect: bool) -> bytes:
    """Encrypt or decrypt with the current Windows user's own key (DPAPI), through ctypes: no extra package needed."""
    import ctypes
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]

    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    pblob = ctypes.POINTER(Blob)
    if protect:
        fn = crypt32.CryptProtectData
        fn.argtypes = [pblob, wintypes.LPCWSTR, pblob, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pblob]
    else:
        fn = crypt32.CryptUnprotectData
        fn.argtypes = [pblob, ctypes.c_void_p, pblob, ctypes.c_void_p, ctypes.c_void_p, wintypes.DWORD, pblob]
    fn.restype = wintypes.BOOL

    def blob_of(raw: bytes):
        buf = ctypes.create_string_buffer(raw, len(raw))                 # keep a reference so it is not freed early
        return Blob(len(raw), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))), buf

    data_in, keep_data = blob_of(data)
    entropy, keep_entropy = blob_of(_DPAPI_ENTROPY)
    out = Blob()
    ui_forbidden = 0x01                                                  # never pop up a Windows dialog
    ok = fn(ctypes.byref(data_in), "DiskWise sign-in key" if protect else None, ctypes.byref(entropy),
            None, None, ui_forbidden, ctypes.byref(out))
    if not ok:
        raise OSError(ctypes.get_last_error(), "Windows could not " + ("protect" if protect else "unprotect") + " the sign-in key")
    try:
        return ctypes.string_at(out.pbData, out.cbData)
    finally:
        kernel32.LocalFree(ctypes.cast(out.pbData, ctypes.c_void_p))


def _protect(data: bytes) -> bytes:
    return _dpapi(data, True)


def _unprotect(blob: bytes) -> bytes:
    return _dpapi(blob, False)


def _read_plain_secret(path: Path) -> str | None:
    try:
        value = path.read_text(encoding="utf-8").strip()
    except (OSError, UnicodeDecodeError):
        return None
    return value if len(value) >= MIN_SECRET_LENGTH else None


def _write_private(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_bytes(data)
    os.replace(tmp, path)                       # replaced in one step, so a crash never leaves half a key
    try:
        path.chmod(0o600)                       # best effort; Windows ignores most of this
    except OSError:
        pass


def _erase(path: Path) -> None:
    """Delete a plain-text key file, overwriting it first. Best effort: an SSD may still hold old copies."""
    if not path.exists():
        return
    try:
        size = path.stat().st_size
        with open(path, "r+b") as fh:
            fh.write(b"\0" * size)
            fh.flush()
            os.fsync(fh.fileno())
    except OSError:
        pass
    try:
        path.unlink()
    except OSError:
        pass


def _store_protected(data_dir: Path, value: str) -> bool:
    """Save the key encrypted. True only if the saved copy decrypts back to the same value."""
    try:
        blob = _protect(value.encode("utf-8"))
        if _unprotect(blob).decode("utf-8") != value:
            return False
        _write_private(data_dir / PROTECTED_SECRET_FILE, blob)
        return True
    except Exception:
        return False


def load_or_create_secret(data_dir: Path) -> str:
    """Signing key for login tokens. Created once and reused so sessions survive restarts; never leaves this folder.

    On Windows it is stored encrypted with the user's own Windows key (DPAPI), so copying the folder to another PC or
    account, or reading it as a different Windows user, does not reveal it. An old plain-text key is upgraded in place,
    which keeps everyone signed in. Where protection is unavailable the plain file is used, as before.
    """
    plain_path = data_dir / SECRET_FILE
    if USE_DPAPI:
        protected_path = data_dir / PROTECTED_SECRET_FILE
        if protected_path.is_file():
            try:
                value = _unprotect(protected_path.read_bytes()).decode("utf-8").strip()
                if len(value) >= MIN_SECRET_LENGTH:
                    _erase(plain_path)                                   # leftover from an older version
                    return value
            except Exception:
                pass                                                     # other PC/account or damaged: make a new key below
        value = _read_plain_secret(plain_path) or secrets.token_urlsafe(48)
        if _store_protected(data_dir, value):
            _erase(plain_path)
            return value
        if _read_plain_secret(plain_path) != value:                      # protection failed: keep the app working
            _write_private(plain_path, value.encode("utf-8"))
        return value
    existing = _read_plain_secret(plain_path)
    if existing:
        return existing
    value = secrets.token_urlsafe(48)
    _write_private(plain_path, value.encode("utf-8"))
    return value


def build_environment(data_dir: Path, port: int, dist: Path, secret: str) -> dict:
    origins = f"http://{HOST}:{port},http://localhost:{port}"
    return {
        "DISKWISE_DATABASE_URL": f"sqlite:///{(data_dir / 'diskwise.db').as_posix()}",
        "DISKWISE_STORAGE_DIR": str(data_dir / "storage"),
        "DISKWISE_AUTH_SECRET_KEY": secret,
        "DISKWISE_CORS_ORIGINS": origins,
        "DISKWISE_FRONTEND_DIST": str(dist),
        "DISKWISE_COOKIE_SECURE": "false",       # plain http on localhost
        "DISKWISE_AUTO_CREATE_TABLES": "true",
    }


def _healthy(url: str, timeout: float = 1.5) -> bool:
    try:
        with urllib.request.urlopen(f"{url}/api/health", timeout=timeout) as r:
            return r.status == 200 and json.load(r).get("status") == "ok"
    except Exception:
        return False


def running_instance(data_dir: Path) -> str | None:
    """URL of a DiskWise server started by an earlier launch and still answering, else None."""
    try:
        info = json.loads((data_dir / "desktop.json").read_text(encoding="utf-8"))
        url = f"http://{HOST}:{int(info['port'])}"
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return url if _healthy(url) else None


def wait_until_healthy(url: str, timeout: float = 90.0, alive=lambda: True) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline and alive():
        if _healthy(url):
            return True
        time.sleep(0.25)
    return False


# ----------------------------------------------------------------------------- user feedback
def fatal(message: str, log=None) -> None:
    if log:
        log.write(f"FATAL: {message}\n")
    shown = False
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, APP_NAME, 0x10)
            shown = True
        except Exception:
            pass
    if not shown:
        try:
            import tkinter
            from tkinter import messagebox
            root = tkinter.Tk(); root.withdraw()
            messagebox.showerror(APP_NAME, message)
            shown = True
        except Exception:
            pass
    if not shown:
        print(message, file=sys.stderr)
    raise SystemExit(1)


def _control_window(url: str) -> None:
    """Fallback when no native web view is available: open the browser and keep a small window to stop the app."""
    import webbrowser
    try:
        import tkinter
    except ImportError:
        webbrowser.open(url)
        print(f"{APP_NAME} is running at {url}. Press Ctrl+C to stop.")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        return
    webbrowser.open(url)
    root = tkinter.Tk()
    root.title(APP_NAME)
    root.geometry("360x150")
    tkinter.Label(root, text=f"{APP_NAME} is running.\n{url}", pady=14).pack()
    tkinter.Button(root, text="Open in browser", command=lambda: webbrowser.open(url)).pack(pady=2)
    tkinter.Button(root, text="Quit", command=root.destroy).pack(pady=2)
    root.mainloop()


def webview_storage_dir(data_dir: Path) -> Path:
    """Where the window keeps its cookies. Inside the user's own DiskWise folder, next to the database."""
    path = data_dir / "webview"
    path.mkdir(parents=True, exist_ok=True)
    return path


def open_window(url: str, headless: bool = False, log=None, data_dir: Path | None = None) -> None:
    """Show the app until the user closes it."""
    if headless:
        print(f"{APP_NAME} is running at {url}. Press Ctrl+C to stop.")
        try:
            threading.Event().wait()
        except KeyboardInterrupt:
            pass
        return
    try:
        import webview
    except ImportError:
        if log:
            log.write("pywebview is not installed; using the browser fallback.\n")
        return _control_window(url)
    try:
        try:
            webview.settings["ALLOW_DOWNLOADS"] = True          # reports and original FITS downloads
        except Exception:
            pass
        webview.create_window(APP_NAME, url, width=1360, height=880, min_size=(1000, 640))
        # pywebview's default is a private window that forgets every cookie on exit, which signs the user out each
        # time the app closes. A persistent profile keeps the sign-in cookies, so the next launch restores the session.
        webview.start(private_mode=False, storage_path=str(webview_storage_dir(data_dir or app_data_dir())))
    except Exception as exc:                                    # e.g. the WebView2 runtime is missing
        if log:
            log.write(f"Native window failed ({exc!r}); using the browser fallback.\n")
        _control_window(url)


# ----------------------------------------------------------------------------- entry point
def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=APP_NAME)
    p.add_argument("--no-window", action="store_true", help="run the server only (no window); stop with Ctrl+C")
    p.add_argument("--port", type=int, default=0, help="fixed port (default: any free port)")
    p.add_argument("--data-dir", type=Path, default=None, help="where the database and files are kept")
    args = p.parse_args(argv)

    data_dir = (args.data_dir.resolve() if args.data_dir else adopt_legacy_data(app_data_dir(), legacy_data_dir()).resolve())
    data_dir.mkdir(parents=True, exist_ok=True)
    log = open(data_dir / "desktop.log", "a", buffering=1, encoding="utf-8")
    if sys.stdout is None or sys.stderr is None:               # pythonw has no console; uvicorn needs a stream
        sys.stdout = sys.stderr = log
    log.write(f"\n--- {time.strftime('%Y-%m-%d %H:%M:%S')} starting ---\n")

    existing = running_instance(data_dir)
    if existing:                                                # a second launch just opens another window
        open_window(existing, args.no_window, log, data_dir)
        return 0

    root = project_root()
    dist = frontend_dist(root)
    if not (dist / "index.html").is_file():
        fatal(f"The interface has not been built yet.\n\nIn the 'frontend' folder run:\n    npm ci\n    npm run build:app\n\n(expected {dist})", log)

    port = args.port or free_port()
    os.environ.update(build_environment(data_dir, port, dist, load_or_create_secret(data_dir)))
    sys.path.insert(0, str(root))
    try:
        import logging

        import uvicorn

        from backend.app.main import create_app
        logging.basicConfig(stream=log, level=logging.WARNING, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
        server = uvicorn.Server(uvicorn.Config(create_app(), host=HOST, port=port, log_config=None, access_log=False))
    except Exception as exc:
        import traceback
        log.write(traceback.format_exc())
        fatal(f"{APP_NAME} could not start:\n\n{exc}\n\nDetails are in:\n{data_dir / 'desktop.log'}", log)

    crashed: list[BaseException] = []

    def serve() -> None:
        try:
            server.run()
        except BaseException as exc:                            # noqa: BLE001 - report instead of dying silently
            crashed.append(exc)

    thread = threading.Thread(target=serve, daemon=True, name="diskwise-server")
    thread.start()
    url = f"http://{HOST}:{port}"
    if not wait_until_healthy(url, alive=thread.is_alive):
        detail = f"\n\n{crashed[0]!r}" if crashed else ""
        fatal(f"The local server did not start.{detail}\n\nDetails are in:\n{data_dir / 'desktop.log'}", log)

    info_path = data_dir / "desktop.json"
    info_path.write_text(json.dumps({"port": port, "pid": os.getpid()}), encoding="utf-8")
    try:
        open_window(url, args.no_window, log, data_dir)
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        try:
            info_path.unlink()
        except OSError:
            pass
        log.write("stopped\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
