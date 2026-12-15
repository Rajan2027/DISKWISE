"""Private file storage. Keys are server-generated; clients never supply paths."""
from __future__ import annotations

import re
import uuid
from pathlib import Path, PurePath

_KEY_RE = re.compile(r"^[0-9a-f]{32}$")


class Storage:
    def __init__(self, root: Path):
        self.root = Path(root).resolve()
        for sub in ("raw", "processed", "staging", "models"):
            (self.root / sub).mkdir(parents=True, exist_ok=True)

    @staticmethod
    def new_key() -> str:
        return uuid.uuid4().hex

    def path(self, kind: str, key: str, suffix: str) -> Path:
        if kind not in ("raw", "processed", "staging", "models") or not _KEY_RE.match(key):
            raise ValueError("invalid storage reference")
        p = (self.root / kind / f"{key}{suffix}").resolve()
        if self.root not in p.parents:           # defence in depth against traversal
            raise ValueError("path escapes storage root")
        return p

    def remove(self, kind: str, key: str, suffix: str) -> None:
        try:
            self.path(kind, key, suffix).unlink(missing_ok=True)
        except (ValueError, OSError):
            pass


def safe_display_name(name: str | None) -> str:
    """For display only; never used to build a filesystem path."""
    base = PurePath((name or "unnamed").replace("\\", "/")).name
    base = "".join(ch for ch in base if ch.isprintable())[:255].strip()
    return base or "unnamed"


ALLOWED_SUFFIXES = (".fits", ".fit", ".fts")
