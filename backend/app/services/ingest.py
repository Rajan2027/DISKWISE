
"""Upload ingestion: stream -> size limit -> FITS validation -> dedupe -> store."""

from __future__ import annotations

import hashlib
import os
import sys
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Make the project root importable.
# Expected structure:
# diskwise-phase04-test/
# ├── diskwise_core/
# │   └── fits_io.py
# └── backend/
#     └── app/
#         └── services/
#             └── ingest.py

PROJECT_ROOT = Path(__file__).resolve().parents[3]

if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from diskwise_core import fits_io

from ..models import Image
from ..schemas import UploadFileResult
from .storage import ALLOWED_SUFFIXES, Storage, safe_display_name

CHUNK = 1 << 20


async def ingest_upload(
    db: Session,
    storage: Storage,
    dataset_id: int,
    up: UploadFile,
    max_bytes: int,
    layer: int = 0,
) -> UploadFileResult:

    name = safe_display_name(up.filename or "unnamed.fits")

    if not name.lower().endswith(ALLOWED_SUFFIXES):
        return UploadFileResult(
            filename=name,
            status="rejected",
            detail="Unsupported extension (expected .fits/.fit/.fts).",
        )

    staged = storage.path("staging", storage.new_key(), ".part")
    raw_path = None

    h = hashlib.sha256()
    size = 0

    try:
        # Stream upload with size validation.
        with open(staged, "wb") as out:
            while chunk := await up.read(CHUNK):
                size += len(chunk)

                if size > max_bytes:
                    return UploadFileResult(
                        filename=name,
                        status="rejected",
                        detail=(
                            f"File exceeds the "
                            f"{max_bytes // (1024 * 1024)} MB limit."
                        ),
                    )

                h.update(chunk)
                out.write(chunk)

        if size == 0:
            return UploadFileResult(
                filename=name,
                status="rejected",
                detail="Empty file.",
            )

        digest = h.hexdigest()

        # Check for an existing identical image.
        existing = db.scalar(
            select(Image).where(
                Image.dataset_id == dataset_id,
                Image.sha256 == digest,
            )
        )

        if existing:
            return UploadFileResult(
                filename=name,
                status="duplicate",
                image_id=existing.id,
                detail=(
                    "Identical content already stored as "
                    f"'{existing.original_filename}'."
                ),
            )

        # Validate actual FITS content.
        try:
            loaded = fits_io.load_fits(staged, layer=layer)

        except fits_io.FitsError as exc:
            return UploadFileResult(
                filename=name,
                status="rejected",
                detail=str(exc),
            )

        # Move validated FITS file into permanent storage.
        key = storage.new_key()
        raw_path = storage.path("raw", key, ".fits")

        os.replace(staged, raw_path)

        img = Image(
            owner_id=db.info.get("owner_id"),
            dataset_id=dataset_id,
            original_filename=name,
            storage_key=key,
            sha256=digest,
            size_bytes=size,
            height=loaded.image.shape[0],
            width=loaded.image.shape[1],
            original_shape=list(loaded.original_shape),
            layer_used=loaded.layer_used,
            meta=loaded.metadata,
            warnings=loaded.warnings,
        )

        db.add(img)

        try:
            db.commit()
            db.refresh(img)

        except IntegrityError:
            db.rollback()

            storage.remove("raw", key, ".fits")
            raw_path = None

            return UploadFileResult(
                filename=name,
                status="duplicate",
                detail="Duplicate detected during concurrent upload.",
            )

        return UploadFileResult(
            filename=name,
            status="stored",
            image_id=img.id,
            detail="; ".join(loaded.warnings) or None,
        )

    except Exception:
        db.rollback()

        # Remove stored file if database persistence failed.
        if raw_path is not None:
            try:
                raw_path.unlink(missing_ok=True)
            except OSError:
                pass

        raise

    finally:
        # Always clean up temporary upload.
        try:
            staged.unlink(missing_ok=True)
        except OSError:
            pass
