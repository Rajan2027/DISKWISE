"""Morphology measurements.

`compute_legacy_features` reproduces the notebook (normalized units, image-centre,
circular annuli) and is flagged as such. `radial_profile` is the geometry-aware
replacement: explicit centre, optional de-projection, physical units when a
pixel scale is known. Rings/gaps are *candidates*, never planet detections.
"""
from __future__ import annotations

import numpy as np
from scipy.ndimage import gaussian_filter1d, label
from scipy.signal import find_peaks

LEGACY_UNITS_NOTE = "legacy: normalized pixel units, image-centre, circular annuli; not physical"


def estimate_center(img: np.ndarray, frac: float = 0.5) -> tuple[float, float, list]:
    """Flux-weighted centroid of pixels above frac*max. Returns (cy, cx, warnings)."""
    img = np.nan_to_num(np.asarray(img, dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
    if img.ndim != 2 or not img.size:
        raise ValueError("Morphology requires a non-empty 2D image.")
    # A centroid is undefined when there is no positive emission. Return the
    # geometric centre explicitly instead of allowing 0/0 to poison every
    # downstream radial measurement with NaNs.
    positive = np.clip(img, 0.0, None)
    peak = float(positive.max())
    if peak <= 0.0:
        cy, cx = (img.shape[0] - 1) / 2.0, (img.shape[1] - 1) / 2.0
        return float(cy), float(cx), ["No positive signal; geometric image centre used."]
    m = positive > frac * peak
    ys, xs = np.nonzero(m)
    w = positive[m]
    weight_sum = float(w.sum())
    if not np.isfinite(weight_sum) or weight_sum <= 0:
        cy, cx = (img.shape[0] - 1) / 2.0, (img.shape[1] - 1) / 2.0
        return float(cy), float(cx), ["Centroid weights are undefined; geometric image centre used."]
    cy, cx = float((ys * w).sum() / weight_sum), float((xs * w).sum() / weight_sum)
    warns = []
    if np.hypot(cy - (img.shape[0] - 1) / 2, cx - (img.shape[1] - 1) / 2) > 0.1 * min(img.shape):
        warns.append("Estimated centre is >10% of image size from the geometric centre; "
                     "emission may be asymmetric or off-centre.")
    return cy, cx, warns


def compute_legacy_features(img: np.ndarray) -> dict:
    img = np.nan_to_num(np.asarray(img, dtype=np.float64), nan=0.0, posinf=0.0, neginf=0.0)
    if img.ndim != 2 or not img.size:
        raise ValueError("Morphology requires a non-empty 2D image.")
    H, W = img.shape
    Y, X = np.ogrid[:H, :W]
    r = np.hypot(X - W / 2, Y - H / 2) / (min(H, W) / 2)
    # Negative background-subtracted pixels are valid measurements, but a
    # near-zero signed total makes fractional flux metrics unstable.
    total = float(img.sum())
    central = float(img[r < 0.2].mean()) if (r < 0.2).any() else 0.0
    prof = [img[(r >= a) & (r < b)].mean() for a, b in zip(np.linspace(0, 1, 21)[:-1], np.linspace(0, 1, 21)[1:])
            if ((r >= a) & (r < b)).any()]
    left, right = img[:, : W // 2].sum(), img[:, W // 2:].sum()
    _, n_blobs = label(img > 0.5 * img.max())
    denom = total if abs(total) > 1e-10 else np.nan
    ring_fraction = float(img[(r >= 0.3) & (r < 0.7)].sum() / denom) if np.isfinite(denom) else None
    outer_fraction = float(img[r >= 0.7].sum() / denom) if np.isfinite(denom) else None
    return {"total_flux": total, "peak_flux": float(img.max()), "central_flux": central,
            "ring_fraction": ring_fraction,
            "outer_fraction": outer_fraction,
            "radial_std": float(np.std(prof)) if prof else 0.0,
            "asymmetry": float(abs(left - right) / (left + right + 1e-10)),
            "n_bright_regions": int(n_blobs), "units_note": LEGACY_UNITS_NOTE}


def count_bright_regions(img: np.ndarray, k_sigma: float = 5.0, min_area: int = 9) -> int:
    """Connected regions above median + k*MAD-sigma with a minimum area (noise-robust)."""
    img = np.nan_to_num(img)
    med = np.median(img)
    sigma = 1.4826 * np.median(np.abs(img - med))
    thr = med + k_sigma * max(sigma, 1e-12)
    lab, n = label(img > thr)
    if n == 0:
        return 0
    sizes = np.bincount(lab.ravel())[1:]
    return int((sizes >= min_area).sum())


def radial_profile(img: np.ndarray, center: tuple[float, float] | None = None, n_bins: int = 50,
                   r_max_pix: float | None = None, inclination_deg: float | None = None,
                   pa_deg: float | None = None, pixel_scale_arcsec: float | None = None) -> dict:
    """Azimuthally averaged profile. PA is measured from +y toward +x of the array
    (document the convention at call sites); inclination 0 = face-on."""
    img = np.nan_to_num(img.astype(np.float64))
    warns = []
    if img.ndim != 2 or not img.size:
        raise ValueError("Radial profile requires a non-empty 2D image.")
    if center is None:
        cy, cx, w = estimate_center(img)
        warns += w
    else:
        cy, cx = center
    yy, xx = np.indices(img.shape)
    dy, dx = yy - cy, xx - cx
    if inclination_deg is not None and pa_deg is not None:
        pa = np.deg2rad(pa_deg)
        major = dy * np.cos(pa) + dx * np.sin(pa)
        minor = -dy * np.sin(pa) + dx * np.cos(pa)
        r = np.hypot(major, minor / max(np.cos(np.deg2rad(inclination_deg)), 1e-3))
    else:
        r = np.hypot(dy, dx)
        warns.append("No inclination/PA supplied: circular annuli used; inclined disks will smear features.")
    rmax = r_max_pix or min(img.shape) / 2
    edges = np.linspace(0, rmax, n_bins + 1)
    idx = np.digitize(r.ravel(), edges) - 1
    ok = (idx >= 0) & (idx < n_bins)
    counts = np.bincount(idx[ok], minlength=n_bins)
    sums = np.bincount(idx[ok], weights=img.ravel()[ok], minlength=n_bins)
    prof = np.where(counts > 0, sums / np.maximum(counts, 1), np.nan)
    rc = 0.5 * (edges[:-1] + edges[1:])
    scale = pixel_scale_arcsec
    return {"r_pix": rc, "r_arcsec": rc * scale if scale else None, "profile": prof, "counts": counts,
            "center_yx": (float(cy), float(cx)), "warnings": warns,
            "params": {"n_bins": n_bins, "r_max_pix": float(rmax), "inclination_deg": inclination_deg,
                       "pa_deg": pa_deg, "pixel_scale_arcsec": scale}}


def find_ring_gap_candidates(r: np.ndarray, profile: np.ndarray, smooth_sigma_bins: float = 1.0,
                             prominence_frac: float = 0.05) -> dict:
    """Candidate rings (local maxima) and gaps (minima between two rings).
    Depth = 1 - I_min / min(I_peak_left, I_peak_right). Candidates only."""
    p = np.nan_to_num(profile, nan=0.0)
    if smooth_sigma_bins > 0:
        p = gaussian_filter1d(p, smooth_sigma_bins)
    scale = p.max() if p.max() > 0 else 1.0
    peaks, _ = find_peaks(p, prominence=prominence_frac * scale)
    gaps = []
    for a, b in zip(peaks[:-1], peaks[1:]):
        j = a + int(np.argmin(p[a:b + 1]))
        ref = min(p[a], p[b])
        depth = float(1 - p[j] / ref) if ref > 0 else 0.0
        if depth >= prominence_frac:
            gaps.append({"r": float(r[j]), "depth": depth})
    return {"ring_candidates_r": [float(r[i]) for i in peaks], "gap_candidates": gaps,
            "params": {"smooth_sigma_bins": smooth_sigma_bins, "prominence_frac": prominence_frac},
            "note": "Candidate structures only; not evidence of planets."}
