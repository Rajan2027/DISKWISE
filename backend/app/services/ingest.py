"""Upload ingestion: stream -> size limit -> real FITS validation -> dedupe -> store."""
from __future__ import annotations

import hashlib
import os

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from diskwise_core import fits_io

from ..models import Image
from ..schemas import UploadFileResult
from .storage import ALLOWED_SUFFIXES, Storage, safe_display_name

CHUNK = 1 << 20


async def ingest_upload(db: Session, storage: Storage, dataset_id: int, up: UploadFile,
                        max_bytes: int, layer: int = 0) -> UploadFileResult:
    name = safe_display_name(up.filename)
    if not name.lower().endswith(ALLOWED_SUFFIXES):
        return UploadFileResult(filename=name, status="rejected", detail="Unsupported extension (expected .fits/.fit/.fts).")

    staged = storage.path("staging", storage.new_key(), ".part")
    h, size = hashlib.sha256(), 0
    try:
        with open(staged, "wb") as out:
            while chunk := await up.read(CHUNK):
                size += len(chunk)
                if size > max_bytes:
                    return UploadFileResult(filename=name, status="rejected",
                                            detail=f"File exceeds the {max_bytes // (1024 * 1024)} MB limit.")
                h.update(chunk)
                out.write(chunk)
        if size == 0:
            return UploadFileResult(filename=name, status="rejected", detail="Empty file.")
        digest = h.hexdigest()

        existing = db.scalar(select(Image).where(Image.dataset_id == dataset_id, Image.sha256 == digest))
        if existing:
            return UploadFileResult(filename=name, status="duplicate", image_id=existing.id,
                                    detail=f"Identical content already stored as '{existing.original_filename}'.")
        try:                                   # content, not extension, decides validity
            loaded = fits_io.load_fits(staged, layer=layer)
        except fits_io.FitsError as exc:
            return UploadFileResult(filename=name, status="rejected", detail=str(exc))

        key = storage.new_key()
        os.replace(staged, storage.path("raw", key, ".fits"))
        img = Image(owner_id=db.info.get("owner_id"), dataset_id=dataset_id, original_filename=name, storage_key=key, sha256=digest,
                    size_bytes=size, height=loaded.image.shape[0], width=loaded.image.shape[1],
                    original_shape=list(loaded.original_shape), layer_used=loaded.layer_used,
                    meta=loaded.metadata, warnings=loaded.warnings)
        db.add(img)
        try:
            db.commit()
        except IntegrityError:                 # concurrent duplicate upload
            db.rollback()
            storage.remove("raw", key, ".fits")
            return UploadFileResult(filename=name, status="duplicate", detail="Duplicate detected.")
        return UploadFileResult(filename=name, status="stored", image_id=img.id,
                                detail="; ".join(loaded.warnings) or None)
    finally:
        try:
            staged.unlink(missing_ok=True)     # temp cleanup on every path
        except OSError:
            pass
