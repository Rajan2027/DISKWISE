"""FITS loading with metadata capture. Never modifies the source file."""
from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from astropy.io import fits


class FitsError(ValueError):
    """Raised when a file is not a usable FITS image."""


@dataclass
class FitsImage:
    image: np.ndarray                      # 2-D float32, raw units, NaNs preserved
    layer_used: int | None
    original_shape: tuple
    metadata: dict = field(default_factory=dict)
    warnings: list = field(default_factory=list)


def file_sha256(path: str | Path, chunk: int = 1 << 20) -> str:
    """Content hash, used for duplicate detection (never trust filenames)."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while block := f.read(chunk):
            h.update(block)
    return h.hexdigest()


_UNIT_TO_ARCSEC = {"deg": 3600.0, "arcsec": 1.0, "arcmin": 60.0, "rad": 206264.806}


def _pixel_scale_arcsec(header) -> float | None:
    """Pixel scale in arcsec. A full CD matrix takes precedence (FITS WCS convention): the scale is the square
    root of |det CD|, i.e. the side of a square pixel with the same area (exact for square, rotated pixels).
    Otherwise CDELT2/CDELT1 is used. Returns None when neither is usable; nothing is guessed."""
    unit = str(header.get("CUNIT2", header.get("CUNIT1", "deg"))).strip().lower()
    factor = _UNIT_TO_ARCSEC.get(unit)
    if factor is None:
        return None
    if all(k in header for k in ("CD1_1", "CD1_2", "CD2_1", "CD2_2")):
        try:
            det = abs(float(header["CD1_1"]) * float(header["CD2_2"]) - float(header["CD1_2"]) * float(header["CD2_1"]))
        except (TypeError, ValueError):
            det = 0.0
        if det > 0 and np.isfinite(det):
            return float(np.sqrt(det)) * factor
    for key in ("CDELT2", "CDELT1"):
        if key in header:
            try:
                val = abs(float(header[key]))
            except (TypeError, ValueError):
                continue
            key_unit = str(header.get("CUNIT2" if key == "CDELT2" else "CUNIT1", "deg")).strip().lower()
            key_factor = _UNIT_TO_ARCSEC.get(key_unit)
            if key_factor and val > 0:
                return val * key_factor
    return None


def extract_metadata(header) -> tuple[dict, list]:
    """Pull optional metadata. Absent fields are reported, never invented."""
    md, warns = {}, []
    md["bunit"] = header.get("BUNIT")
    md["object"] = header.get("OBJECT")
    md["telescope"] = header.get("TELESCOP")
    md["pixel_scale_arcsec"] = _pixel_scale_arcsec(header)
    for k_out, k_hdr in (("beam_major_deg", "BMAJ"), ("beam_minor_deg", "BMIN"),
                         ("beam_pa_deg", "BPA"), ("rest_frequency_hz", "RESTFRQ")):
        md[k_out] = float(header[k_hdr]) if k_hdr in header else None
    freq = md["rest_frequency_hz"]
    md["wavelength_um"] = (299792458.0 / freq) * 1e6 if freq else None
    for name in ("bunit", "pixel_scale_arcsec", "wavelength_um"):
        if md[name] is None:
            warns.append(f"Missing metadata: {name}. Physical units/scales unavailable.")
    if md["beam_major_deg"] is None:
        warns.append("Missing beam (BMAJ/BMIN/BPA): resolution-dependent measurements are unreliable.")
    else:
        absent = [k for k, v in (("BMIN", md["beam_minor_deg"]), ("BPA", md["beam_pa_deg"])) if v is None]
        if absent:
            warns.append(f"Incomplete beam: BMAJ is present but {'/'.join(absent)} missing; the beam shape or "
                         "orientation is unknown, so resolution-dependent measurements are unreliable.")
    return md, warns


def load_header(path: str | Path):
    """Header of the same HDU that load_fits reads. The file is opened read-only and never modified."""
    try:
        with fits.open(Path(path), memmap=False) as hdul:
            hdu = next((h for h in hdul if h.data is not None and np.ndim(h.data) >= 2), None)
            if hdu is None:
                raise FitsError("No image HDU with >=2 dimensions found.")
            return hdu.header.copy()
    except FitsError:
        raise
    except Exception as exc:
        raise FitsError(f"Not a readable FITS file: {exc}") from exc


def load_fits(path: str | Path, layer: int = 0, min_size: int = 16) -> FitsImage:
    """Load one 2-D plane from a FITS file.

    The layer index is a parameter and is recorded; whether layer 0 is the
    physically correct plane must be verified against the data's headers.
    """
    path = Path(path)
    try:
        with fits.open(path, memmap=False) as hdul:
            hdu = next((h for h in hdul if h.data is not None and np.ndim(h.data) >= 2), None)
            if hdu is None:
                raise FitsError("No image HDU with >=2 dimensions found.")
            raw = np.asarray(hdu.data)
            header = hdu.header.copy()
    except FitsError:
        raise
    except Exception as exc:  # astropy raises many types for malformed files
        raise FitsError(f"Not a readable FITS file: {exc}") from exc

    original_shape = tuple(raw.shape)
    data = np.squeeze(raw)
    warns: list[str] = []
    layer_used: int | None = None
    if data.ndim == 2:
        img = data
    elif data.ndim == 3:
        if not 0 <= layer < data.shape[0]:
            raise FitsError(f"layer {layer} out of range for shape {data.shape}.")
        img, layer_used = data[layer], layer
        warns.append(f"Multi-plane data {original_shape}: using plane {layer}; verify it is the intended plane.")
    else:
        raise FitsError(f"Unsupported data shape after squeeze: {data.shape}.")

    img = np.ascontiguousarray(img, dtype=np.float32)
    if min(img.shape) < min_size:
        raise FitsError(f"Image too small: {img.shape}.")
    finite = np.isfinite(img)
    if not finite.any():
        raise FitsError("Image contains no finite pixels.")
    if finite.mean() < 1.0:
        warns.append(f"{100 * (1 - finite.mean()):.2f}% of pixels are NaN/Inf.")

    md, md_warns = extract_metadata(header)
    return FitsImage(img, layer_used, original_shape, md, warns + md_warns)
