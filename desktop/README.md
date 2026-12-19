# DiskWise desktop app

A normal window on your computer instead of two terminals. Double-click **DiskWise**; it starts the backend on a free local port (never the Docker/8000 clash), serves the interface from the same process and shows it in its own window. Everything stays on this computer: the server only listens on `127.0.0.1`.

> **Status:** written and partly tested, **not yet run end to end**. The pure helpers (data folder, secret, ports, instance detection, environment) pass 9 tests here; the interface-serving code has backend tests that have not been run; the window itself, `setup_desktop.ps1` and the shortcut have never been executed. Expect to report one or two problems on first run.

## Set up (Windows, one time)

You need Python 3.12 and Node 18 or newer, plus an internet connection for the first install. From the project folder:

```powershell
powershell -ExecutionPolicy Bypass -File desktop\setup_desktop.ps1
```

It creates `.venv`, installs the Python packages (several minutes: PyTorch is large), installs `pywebview`, builds the interface with `npm run build:app`, and puts **DiskWise** shortcuts on your desktop and in the Start menu. If a step fails it stops and says which one.

`npm run build:app` skips the TypeScript type check that `npm run build` does. Use `npm run build` instead when you want that check.

## Run

- Double-click the **DiskWise** shortcut, or `desktop\DiskWise.bat`, or
- `.venv\Scripts\python.exe desktop\diskwise_desktop.py` (add `--no-window` to run only the server, and stop it with Ctrl+C).

First start: create a local account on the sign-up page. Accounts live in your own database; nothing is sent anywhere.

Starting it a second time while it is already running just opens another window on the same server. Closing the last window you opened from the first launch stops the server. **Training or clustering that is still running when you close the app is interrupted**; those jobs are marked failed the next time it starts, and you can re-run them from Analysis history.

## Where your data is

Earlier versions called the app "DiskWise AI" and kept data in a folder with that name. The first start of this version moves that folder to the new name, so existing accounts and results carry over. The old Start-menu and desktop shortcuts are removed when you run `create_shortcut.ps1` again.

| | |
|---|---|
| Windows | `%APPDATA%\DiskWise` |
| macOS | `~/Library/Application Support/DiskWise` |
| Linux | `~/.local/share/diskwise` |

It holds `diskwise.db` (accounts, datasets, results), `storage\` (uploaded FITS files, processed arrays, models), the sign-in key (signs your logins; see below), `webview\\` (the window's saved cookies), and `desktop.log`. To back up, copy the folder while the app is closed. To start completely fresh, close the app and delete the folder. Uninstalling means deleting the project folder, the shortcuts and this data folder. `--data-dir PATH` uses another location.

**The sign-in key.** On Windows it is saved as `secret.key.dpapi`, encrypted with your own Windows account's key (DPAPI), so it cannot be read by another Windows user, or by copying the folder to another PC. An older plain `secret.key` from a previous version is upgraded to this automatically on the next start, and nobody is signed out. On macOS and Linux the key stays a plain file, `secret.key`, restricted to your user. Things to know:

- If you copy the data folder to another PC or Windows account, everyone is asked to sign in once, because the new account cannot decrypt the old key. Datasets and results are not affected.
- Software running as the same Windows user can still use DPAPI to read it. It protects against copied folders, other users and stolen backups, not against malware running as you. Turn on BitLocker for protection if the disk is lost or stolen.
- The database and uploaded files are not encrypted by DiskWise.

## If something goes wrong

- **A message box says the interface has not been built:** in `frontend`, run `npm ci` then `npm run build:app`.
- **The app does not start or the window is blank:** open `desktop.log` in the data folder; the last lines say why. Send me those lines.
- **A small "DiskWise is running" window opens and your browser appears instead of an app window:** the native web view is missing. Run `.venv\Scripts\python.exe -m pip install -r desktop\requirements-desktop.txt`. On older Windows 10 the Microsoft WebView2 runtime may also need installing. The app works the same in the browser.
- **Downloads (reports, original FITS) do nothing in the window:** use the browser fallback (it handles downloads normally) and tell me, so I can adjust the window's download setting.

## Known limits

- **It is not a single-file installer.** It needs this project folder and the virtual environment next to it. A one-file `.exe` is possible but heavy (PyTorch, numba and friends make it several gigabytes) and has to be built and tested on Windows; I have not attempted it.
- **Fonts:** the interface loads its fonts from Google Fonts when you are online and falls back to system fonts offline. Bundling the fonts is a sensible next step.
- **Upgrades:** a new database is created automatically, but an existing one is not migrated when a later version adds columns. Keep a backup of the data folder before upgrading.
- **macOS and Linux:** the launcher code is cross-platform and has not been tried; the setup and shortcut scripts are Windows only.
