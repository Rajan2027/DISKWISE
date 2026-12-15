from __future__ import annotations

import math
import threading
from collections import OrderedDict
from typing import Literal

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from diskwise_core import augment as aug
from diskwise_core import fits_io, preprocessing

from ..auth import get_current_user
from ..deps import get_db, get_storage
from ..models import Image
from ..schemas import ImageOut
from ..services.preview import CMAPS, SCALINGS, _LIMIT_INTERVALS, display_limits, render_png
from ..services.storage import safe_display_name

_CACHE: "OrderedDict[tuple, fits_io.LoadedFits]" = OrderedDict()
_CACHE_LOCK = threading.Lock()
_CACHE_ITEMS, _CACHE_MAX_BYTES = 4, 64 << 20


def _loaded(rec: Image, path) -> "fits_io.LoadedFits":
    """Load the plane in use, keeping a few recent images in memory so hovering and dragging do not re-read the file.
    Callers must treat the result as read-only. Large images (> 64 MB) are not cached. The caller has already
    authorised access to `rec`; the key is the file itself, so nothing is shared between accounts."""
    layer = rec.layer_used or 0
    try:
        key = (str(path), path.stat().st_mtime_ns, layer)
    except OSError:
        key = None
    if key is not None:
        with _CACHE_LOCK:
            hit = _CACHE.get(key)
            if hit is not None:
                _CACHE.move_to_end(key)
                return hit
    loaded = fits_io.load_fits(path, layer=layer)
    if key is not None and loaded.image.nbytes <= _CACHE_MAX_BYTES:
        with _CACHE_LOCK:
            _CACHE[key] = loaded
            while len(_CACHE) > _CACHE_ITEMS:
                _CACHE.popitem(last=False)
    return loaded


router = APIRouter(prefix="/api/images", tags=["images"], dependencies=[Depends(get_current_user)])


def _get(db: Session, image_id: int) -> Image:
    img = db.scalar(select(Image).where(Image.id == image_id, Image.owner_id == db.info.get("owner_id")))
    if not img:
        raise HTTPException(404, "Image not found")
    return img


@router.get("/{image_id}", response_model=ImageOut)
def get_image(image_id: int, db: Session = Depends(get_db)):
    return _get(db, image_id)


@router.get("/{image_id}/preview")
def preview(image_id: int, scaling: str = Query("percentile"), cmap: str = Query("inferno"),
            size: int = Query(512, ge=32, le=2048), stretch: str | None = Query(None),
            vmin: float | None = Query(None), vmax: float | None = Query(None),
            db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Display only. `vmin`/`vmax` set custom black and white points (scaling "custom"); `stretch` is applied between them."""
    from diskwise_core.visualization import STRETCHES
    if scaling not in SCALINGS and scaling != "custom":
        raise HTTPException(422, f"scaling must be one of {sorted(SCALINGS) + ['custom']}")
    if cmap not in CMAPS:
        raise HTTPException(422, f"cmap must be one of {list(CMAPS)}")
    if stretch is not None and stretch not in STRETCHES:
        raise HTTPException(422, f"stretch must be one of {list(STRETCHES)}")
    if (vmin is None) != (vmax is None):
        raise HTTPException(422, "Give both vmin and vmax, or neither.")
    if vmin is not None and not (math.isfinite(vmin) and math.isfinite(vmax) and vmax > vmin):
        raise HTTPException(422, "vmin and vmax must be finite numbers with vmax greater than vmin.")
    if scaling == "custom" and vmin is None:
        raise HTTPException(422, "scaling 'custom' needs vmin and vmax.")
    rec = _get(db, image_id)
    loaded = _loaded(rec, storage.path("raw", rec.storage_key, ".fits"))
    try:
        png = render_png(loaded.image, "percentile" if scaling == "custom" else scaling, cmap, size, stretch, vmin, vmax)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return Response(png, media_type="image/png", headers={"X-Scaling": scaling, "X-Colormap": cmap, "X-Stretch": stretch or "scaling-default",
                                                          "Cache-Control": "private, max-age=300"})


@router.get("/{image_id}/download")
def download(image_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    rec = _get(db, image_id)
    return FileResponse(storage.path("raw", rec.storage_key, ".fits"), media_type="application/fits",
                        filename=safe_display_name(rec.original_filename))


def _processed(db, storage, image_id, preset, size):
    rec = _get(db, image_id)
    loaded = fits_io.load_fits(storage.path("raw", rec.storage_key, ".fits"), layer=rec.layer_used or 0)
    cfg = preprocessing.config_for_preset(preset, size)
    return loaded, preprocessing.preprocess(loaded.image, cfg)


PRESET = Query("legacy", pattern="^(legacy|notebook|flux_preserving)$")
SIZE = Query(128, ge=16, le=512, multiple_of=16)


@router.get("/{image_id}/preprocess-info")
def preprocess_info(image_id: int, preset: str = PRESET, target_size: int = SIZE, db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Quality checks and parameters for the before/after view. Nothing is stored or modified."""
    loaded, res = _processed(db, storage, image_id, preset, target_size)
    raw = loaded.image
    finite = np.isfinite(raw)
    f = raw[finite]
    out = res.image
    return {"image_id": image_id, "preset": preset, "parameters": res.params, "scale_factor": res.scale_factor,
            "raw": {"shape": list(raw.shape), "min": float(f.min()), "max": float(f.max()), "mean": float(f.mean()),
                    "nonfinite_fraction": float(1 - finite.mean()), "unit": loaded.metadata.get("bunit")},
            "processed": {"shape": list(out.shape), "min": float(out.min()), "max": float(out.max()), "mean": float(out.mean()),
                          "nonzero_fraction": float((out > 0).mean())},
            "warnings": loaded.warnings + res.warnings,
            "steps": ["load plane " + str(loaded.layer_used if loaded.layer_used is not None else "(2-D file)"),
                      "replace NaN/Inf with 0", f"normalize: {res.params['normalization']}",
                      f"resize to {target_size}px (antialias={res.params['antialias']})", f"background: {res.params['background']}"]}


@router.get("/{image_id}/processed")
def processed_png(image_id: int, preset: str = PRESET, target_size: int = SIZE, cmap: str = Query("inferno"),
                  db: Session = Depends(get_db), storage=Depends(get_storage)):
    if cmap not in CMAPS:
        raise HTTPException(422, f"cmap must be one of {list(CMAPS)}")
    _, res = _processed(db, storage, image_id, preset, target_size)
    return Response(render_png(res.image, "minmax", cmap, 512), media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


@router.get("/{image_id}/augment-preview")
def augment_preview(image_id: int, kind: Literal["original", "rotate", "hflip", "vflip", "noise", "brightness"] = "original",
                    angle: float = Query(45, ge=0, le=360), sigma: float = Query(0.02, ge=0, le=0.1),
                    factor: float = Query(1.1, ge=0.5, le=1.5), seed: int = Query(0, ge=0),
                    preset: str = PRESET, target_size: int = SIZE, cmap: str = Query("inferno"),
                    db: Session = Depends(get_db), storage=Depends(get_storage)):
    """One augmentation applied to the *preprocessed* image, with explicit parameters (for inspection only)."""
    if cmap not in CMAPS:
        raise HTTPException(422, f"cmap must be one of {list(CMAPS)}")
    _, res = _processed(db, storage, image_id, preset, target_size)
    kw = {"rotate": {"angle": angle}, "hflip": {"hflip": True}, "vflip": {"vflip": True},
          "noise": {"noise_sigma": sigma, "seed": seed}, "brightness": {"brightness": factor}, "original": {}}[kind]
    out = aug.augment(res.image, **kw)
    return Response(render_png(out, "minmax", cmap, 384), media_type="image/png", headers={"Cache-Control": "private, max-age=300"})


# ---- scientific inspection: read-only views of the stored FITS (the original is never modified) -------------------
def _short(value) -> str:
    text = str(value)
    return text if len(text) <= 500 else text[:500] + "…"


def _open(db: Session, storage, image_id: int):
    rec = _get(db, image_id)
    return rec, storage.path("raw", rec.storage_key, ".fits")


@router.get("/{image_id}/header")
def fits_header(image_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    from diskwise_core.wcs_utils import wcs_summary
    _, path = _open(db, storage, image_id)
    try:
        header = fits_io.load_header(path)
    except fits_io.FitsError as exc:
        raise HTTPException(422, f"Unable to read FITS header: {exc}") from exc
    cards = [{"key": str(c.keyword), "value": _short(c.value), "comment": str(c.comment)} for c in header.cards if str(c.keyword)]
    return {"image_id": image_id, "header": cards, "wcs": wcs_summary(header)}


@router.get("/{image_id}/statistics")
def scientific_statistics(image_id: int, db: Session = Depends(get_db), storage=Depends(get_storage)):
    from diskwise_core.visualization import image_statistics
    rec, path = _open(db, storage, image_id)
    loaded = _loaded(rec, path)
    try:
        stats = image_statistics(loaded.image)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"image_id": image_id, "statistics": stats, "metadata": loaded.metadata, "warnings": loaded.warnings}


@router.get("/{image_id}/pixel")
def inspect_pixel(image_id: int, x: int = Query(..., ge=0), y: int = Query(..., ge=0), db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Value and sky position of one pixel. x is the column and y the row, both 0-based, origin lower-left as in the viewer."""
    from diskwise_core.visualization import neighbourhood
    from diskwise_core.wcs_utils import pixel_to_world
    rec, path = _open(db, storage, image_id)
    loaded = _loaded(rec, path)
    h, w = loaded.image.shape
    if x >= w or y >= h:
        raise HTTPException(422, f"Pixel ({x}, {y}) is outside the {w}x{h} image.")
    value = float(loaded.image[y, x])
    try:
        world = pixel_to_world(fits_io.load_header(path), x, y)
    except fits_io.FitsError:
        world = None
    return {"image_id": image_id, "x": x, "y": y, "value": value if np.isfinite(value) else None, "unit": loaded.metadata.get("bunit"), "world": world, "neighbourhood": neighbourhood(loaded.image, x, y)}


@router.get("/{image_id}/histogram")
def intensity_histogram_route(image_id: int, bins: int = Query(128, ge=16, le=1024), db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Pixel-value histogram plus the black/white points each named scaling would use, for choosing custom cuts."""
    from diskwise_core.visualization import intensity_histogram
    rec, path = _open(db, storage, image_id)
    loaded = _loaded(rec, path)
    try:
        hist = intensity_histogram(loaded.image, bins)
        limits = {name: list(display_limits(loaded.image, name)) for name in _LIMIT_INTERVALS}
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"image_id": image_id, **hist, "limits": limits, "unit": loaded.metadata.get("bunit")}


@router.get("/{image_id}/region")
def region_statistics_route(image_id: int, x0: int = Query(..., ge=0), y0: int = Query(..., ge=0),
                            x1: int = Query(..., ge=1), y1: int = Query(..., ge=1),
                            db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Statistics of a rectangle. x is the column and y the row (0-based, origin lower-left); x1 and y1 are exclusive."""
    from diskwise_core.visualization import region_statistics
    rec, path = _open(db, storage, image_id)
    loaded = _loaded(rec, path)
    try:
        stats = region_statistics(loaded.image, x0, y0, x1, y1)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"image_id": image_id, "box": {"x0": x0, "y0": y0, "x1": x1, "y1": y1}, "statistics": stats,
            "unit": loaded.metadata.get("bunit"), "pixel_scale_arcsec": loaded.metadata.get("pixel_scale_arcsec")}


@router.get("/{image_id}/quality")
def image_quality(image_id: int, saturation: float | None = Query(None), db: Session = Depends(get_db), storage=Depends(get_storage)):
    """Robust noise, background and masked-pixel diagnostics. The saturation threshold is optional and supplied by the user."""
    from diskwise_core.quality import quality_summary
    rec, path = _open(db, storage, image_id)
    loaded = fits_io.load_fits(path, layer=rec.layer_used or 0)
    try:
        result = quality_summary(loaded.image, saturation=saturation)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return {"image_id": image_id, "diagnostics": result, "warnings": loaded.warnings}

