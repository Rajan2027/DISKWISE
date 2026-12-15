"""Create a source-only DiskWise archive without private runtime data.

Usage: python scripts/package_source.py [--output dist/diskwise-source.zip]
"""
from __future__ import annotations

import argparse
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]
EXCLUDED_DIRS = {
    ".git", ".venv", "venv", "node_modules", "dist", "build",
    "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache",
    "storage", "data", "uploads", "artifacts", "htmlcov",
}
EXCLUDED_SUFFIXES = {
    ".db", ".sqlite", ".sqlite3", ".pyc", ".pyo", ".pt", ".pth",
    ".pkl", ".pickle", ".npz", ".fits", ".fit", ".fts",
}
EXCLUDED_NAMES = {".env", ".env.local", ".env.production"}


def included(path: Path) -> bool:
    relative = path.relative_to(ROOT)
    if any(part in EXCLUDED_DIRS for part in relative.parts):
        return False
    if path.name in EXCLUDED_NAMES or path.suffix.lower() in EXCLUDED_SUFFIXES:
        return False
    return path.is_file()


def create_archive(output: Path) -> int:
    output = output.resolve()
    output.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for path in sorted(ROOT.rglob("*")):
            if not included(path) or path.resolve() == output:
                continue
            archive.write(path, Path("diskwise") / path.relative_to(ROOT))
            count += 1
    return count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "dist" / "diskwise-source.zip")
    args = parser.parse_args()
    count = create_archive(args.output)
    print(f"Created {args.output} with {count} source/configuration files.")
    print("Excluded private databases, environment files, runtime storage, model checkpoints, "
          "processed arrays, FITS data, caches, and compiled Python files.")


if __name__ == "__main__":
    main()
