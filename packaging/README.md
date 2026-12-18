# Building the DiskWise Windows installer

Result: one file, `DiskWise-Setup-<version>.exe`. Anyone double-clicks it, clicks Next, and gets a Start-menu entry
(and optionally a desktop shortcut). No Python, Node or command line needed on their PC. All code, the built
interface and the libraries (PyTorch, UMAP, HDBSCAN, astropy ...) are inside.

## Option A: let GitHub build it (no tools needed on your PC)

1. Push this folder and `.github/workflows/release-windows.yml` to GitHub.
2. **Actions → Build Windows installer → Run workflow** (or push a tag such as `v1.0.0`).
3. Download `DiskWise-Setup` from the run's **Artifacts**. A `v*` tag also attaches it to a GitHub Release.

## Option B: build on your own Windows PC

Needs Python 3.12, Node 22 and Inno Setup 6 (`winget install JRSoftware.InnoSetup`).

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1 -Version 1.0.0
```

Output: `packaging\Output\DiskWise-Setup-1.0.0.exe`. The first run downloads PyTorch and takes a while.

## What users should know

- Their data (accounts, datasets, models) lives in `%APPDATA%\DiskWise`. Uninstalling removes the program only.
- The app opens in its own window. If the Microsoft WebView2 runtime is missing (rare on Windows 10/11), it opens
  the browser instead and keeps a small control window.
- The installer is not code-signed, so Windows SmartScreen shows "unknown publisher" until you buy a signing certificate.
- Upgrading to a version that adds database columns is not migrated automatically (see desktop/README.md). Keep a backup
  of `%APPDATA%\DiskWise` before upgrading.

## What was and was not tested

Tested on Linux with the same PyInstaller spec, without PyTorch: the bundled app starts, `/api/health` is ok, the interface
and deep links are served, sign-up works, and UMAP + HDBSCAN + PCA + astropy run inside the frozen build.
**Not tested:** the Windows build itself, PyTorch inside the bundle, the pywebview window, and the Inno Setup installer.
Expect to fix small things on the first Windows run; the log at `%APPDATA%\DiskWise\desktop.log` says what failed.
