# PyInstaller spec for the DiskWise desktop app.  Build from the repository root:
#     pyinstaller packaging/diskwise.spec --noconfirm --workpath packaging/build --distpath packaging/dist
# Result: packaging/dist/DiskWise/DiskWise.exe  (a folder; the installer wraps it into one Setup.exe)
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

ROOT = Path(SPECPATH).resolve().parent          # SPECPATH is this file's folder
DIST = ROOT / "frontend" / "dist"
if not (DIST / "index.html").is_file():
    raise SystemExit(f"Build the interface first (cd frontend && npm ci && npm run build:app). Missing {DIST}/index.html")

hidden = []
for pkg in ("backend", "diskwise_core", "uvicorn", "webview"):
    try:
        hidden += collect_submodules(pkg)
    except Exception as exc:                      # e.g. pywebview not installed when testing without a window
        print(f"[spec] skipped {pkg}: {exc}")
hidden += ["sqlalchemy.dialects.sqlite", "h11", "httptools", "websockets", "multipart", "python_multipart",
           "anyio._backends._asyncio", "email.mime.text"]
for name in ("hdbscan", "umap", "pynndescent", "sklearn.utils._typedefs", "sklearn.neighbors._partition_nodes"):
    try:
        hidden += collect_submodules(name)
    except Exception:
        pass

datas = [(str(DIST), "frontend/dist")]
for pkg in ("astropy", "astropy_iers_data", "matplotlib", "umap", "hdbscan", "sklearn"):
    try:
        datas += collect_data_files(pkg)
    except Exception:
        pass

# Several libraries read their own installed-package metadata at import time (pynndescent, which UMAP imports,
# fails with PackageNotFoundError without it). Verified in a frozen test build.
for dist_name in ("pynndescent", "umap-learn", "hdbscan", "numba", "llvmlite", "scikit-learn", "astropy",
                  "numpy", "scipy", "torch", "torchvision", "pywebview"):
    try:
        datas += copy_metadata(dist_name)
    except Exception:                                 # not installed in this environment (e.g. torch on a test build)
        print(f"[spec] no metadata for {dist_name}")

a = Analysis(
    [str(ROOT / "packaging" / "entry.py")],
    pathex=[str(ROOT), str(ROOT / "desktop")],
    datas=datas,
    hiddenimports=hidden,
    excludes=["pytest", "IPython", "notebook", "jupyter", "sphinx"],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, [],
    exclude_binaries=True,
    name="DiskWise",
    console=False,                                 # no black console window
    icon=str(ROOT / "desktop" / "diskwise.ico") if sys.platform.startswith("win") else None,
    upx=False,                                     # UPX breaks torch and triggers antivirus false positives
)
coll = COLLECT(exe, a.binaries, a.datas, name="DiskWise", upx=False)
