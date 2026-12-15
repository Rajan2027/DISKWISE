"""Resolution-aware image comparison and translation registration utilities.

These routines operate on 2-D arrays and never modify inputs. They are intended
for research workflows; outputs must be checked against image WCS and metadata.
"""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from scipy.ndimage import shift as ndi_shift
from scipy.signal import fftconvolve

@dataclass(frozen=True)
class Beam:
    major_arcsec: float
    minor_arcsec: float
    pa_deg: float = 0.0
    def __post_init__(self):
        if not np.isfinite(self.major_arcsec) or not np.isfinite(self.minor_arcsec):
            raise ValueError("Beam axes must be finite.")
        if self.major_arcsec <= 0 or self.minor_arcsec <= 0:
            raise ValueError("Beam axes must be positive.")
        if self.minor_arcsec > self.major_arcsec:
            raise ValueError("Beam minor axis must not exceed major axis.")
        if not np.isfinite(self.pa_deg):
            raise ValueError("Beam PA must be finite.")


def beam_from_metadata(metadata: dict) -> Beam:
    """Create beam using FITS metadata BMAJ/BMIN (degrees) and BPA (degrees)."""
    major, minor = metadata.get("beam_major_deg"), metadata.get("beam_minor_deg")
    if major is None or minor is None:
        raise ValueError("Missing BMAJ/BMIN beam metadata.")
    pa = metadata.get("beam_pa_deg") or 0.0
    return Beam(float(major) * 3600.0, float(minor) * 3600.0, float(pa))


def common_circular_beam(beams: list[Beam]) -> Beam:
    """Return conservative circular target beam using the largest input axis."""
    if not beams:
        raise ValueError("At least one beam is required.")
    diameter = max(max(b.major_arcsec, b.minor_arcsec) for b in beams)
    return Beam(diameter, diameter, 0.0)


def _beam_covariance(beam: Beam) -> np.ndarray:
    # Covariance in x,y coordinates, using PA measured from north through east.
    fwhm_to_sigma = 1.0 / np.sqrt(8.0 * np.log(2.0))
    a = (beam.major_arcsec * fwhm_to_sigma) ** 2
    b = (beam.minor_arcsec * fwhm_to_sigma) ** 2
    theta = np.deg2rad(beam.pa_deg)
    c, s = np.cos(theta), np.sin(theta)
    rot = np.array([[c, -s], [s, c]])
    return rot @ np.diag([a, b]) @ rot.T


def homogenize_to_circular_beam(image: np.ndarray, beam: Beam, target: Beam,
                                pixel_scale_arcsec: float, mask=None) -> np.ndarray:
    """Convolve image to target circular beam; reject target finer than input.

    Kernel is built from the difference of beam covariance matrices and applied
    with FFT convolution. Masked/non-finite values are normalized locally.
    """
    arr = np.asarray(image, dtype=np.float64)
    if arr.ndim != 2:
        raise ValueError("Image must be 2-D.")
    if not np.isfinite(pixel_scale_arcsec) or pixel_scale_arcsec <= 0:
        raise ValueError("Pixel scale must be finite and positive (arcsec/pixel).")
    if not np.isclose(target.major_arcsec, target.minor_arcsec):
        raise ValueError("Target beam must be circular for this routine.")
    diff = _beam_covariance(target) - _beam_covariance(beam)
    eig = np.linalg.eigvalsh(diff)
    if eig.min() < -1e-8:
        raise ValueError("Target beam is not broad enough to homogenize this input.")
    diff = (diff / (pixel_scale_arcsec ** 2))
    # Build rotated 2D Gaussian kernel from covariance in pixels.
    if np.max(np.abs(diff)) < 1e-10:
        result = arr.copy()
        if mask is not None:
            result[np.asarray(mask, bool)] = np.nan
        return result.astype(np.float32)
    radius = max(2, int(np.ceil(4 * np.sqrt(max(np.linalg.eigvalsh(diff).max(), 0.0)))))
    y, x = np.mgrid[-radius:radius+1, -radius:radius+1]
    coords = np.stack([x, y], axis=-1)
    inv = np.linalg.pinv(diff)
    expo = np.einsum('...i,ij,...j->...', coords, inv, coords)
    kernel = np.exp(-0.5 * expo)
    kernel /= kernel.sum()
    invalid = ~np.isfinite(arr)
    if mask is not None:
        invalid |= np.asarray(mask, dtype=bool)
        if invalid.shape != arr.shape:
            raise ValueError("Mask shape must match image.")
    valid = (~invalid).astype(float)
    values = np.where(invalid, 0.0, arr)
    num = fftconvolve(values, kernel, mode='same')
    den = fftconvolve(valid, kernel, mode='same')
    with np.errstate(divide='ignore', invalid='ignore'):
        out = num / den
    out[den < 0.5] = np.nan
    return out.astype(np.float32)


def estimate_translation(reference: np.ndarray, moving: np.ndarray, mask=None) -> tuple[float, float]:
    """Estimate shift (dy, dx) to apply to moving using phase correlation."""
    ref, mov = np.asarray(reference, float), np.asarray(moving, float)
    if ref.ndim != 2 or mov.ndim != 2 or ref.shape != mov.shape:
        raise ValueError("Reference and moving images must be same-shaped 2-D arrays.")
    invalid = ~np.isfinite(ref) | ~np.isfinite(mov)
    if mask is not None:
        m = np.asarray(mask, bool)
        if m.shape != ref.shape:
            raise ValueError("Mask shape must match images.")
        invalid |= m
    valid = ~invalid
    if valid.sum() < 16:
        raise ValueError("Too few valid pixels for registration.")
    r = np.where(valid, ref, np.nan)
    m = np.where(valid, mov, np.nan)
    r = np.nan_to_num(r - np.nanmedian(r))
    m = np.nan_to_num(m - np.nanmedian(m))
    # Reduce edge effects and focus the cross-correlation on central data.
    wy = np.hanning(ref.shape[0]) if ref.shape[0] > 2 else np.ones(ref.shape[0])
    wx = np.hanning(ref.shape[1]) if ref.shape[1] > 2 else np.ones(ref.shape[1])
    window = wy[:, None] * wx[None, :]
    f1, f2 = np.fft.fft2(r * window), np.fft.fft2(m * window)
    cross = f1 * np.conj(f2)
    cross /= np.maximum(np.abs(cross), np.finfo(float).eps)
    corr = np.fft.ifft2(cross).real
    peak = np.unravel_index(np.argmax(corr), corr.shape)
    shifts = np.array(peak, dtype=float)
    for i, n in enumerate(ref.shape):
        if shifts[i] > n // 2:
            shifts[i] -= n
    # Subpixel refinement with local parabolic peak interpolation.
    for axis, n in enumerate(ref.shape):
        idx = peak[axis]
        sl = list(peak)
        sl[axis] = (idx - 1) % n; left = corr[tuple(sl)]
        sl[axis] = idx; center = corr[tuple(sl)]
        sl[axis] = (idx + 1) % n; right = corr[tuple(sl)]
        denom = left - 2 * center + right
        if abs(denom) > 1e-12:
            shifts[axis] += 0.5 * (left - right) / denom
    return float(shifts[0]), float(shifts[1])


def apply_translation(image: np.ndarray, shift_yx: tuple[float, float], mask=None) -> np.ndarray:
    """Apply estimated shift using interpolation; input remains unchanged."""
    arr = np.asarray(image, float)
    if arr.ndim != 2:
        raise ValueError("Image must be 2-D.")
    invalid = ~np.isfinite(arr)
    if mask is not None:
        m = np.asarray(mask, bool)
        if m.shape != arr.shape:
            raise ValueError("Mask shape must match image.")
        invalid |= m
    valid = (~invalid).astype(float)
    vals = np.where(invalid, 0, arr)
    moved_vals = ndi_shift(vals, shift=shift_yx, order=1, mode='constant', cval=0, prefilter=False)
    moved_valid = ndi_shift(valid, shift=shift_yx, order=1, mode='constant', cval=0, prefilter=False)
    with np.errstate(divide='ignore', invalid='ignore'):
        out = moved_vals / moved_valid
    out[moved_valid < 0.5] = np.nan
    return out.astype(np.float32)


def compare_aligned(reference: np.ndarray, aligned: np.ndarray, mask=None) -> dict:
    """Basic same-grid comparison; unit compatibility must be checked externally."""
    a, b = np.asarray(reference, float), np.asarray(aligned, float)
    if a.ndim != 2 or b.ndim != 2 or a.shape != b.shape:
        raise ValueError("Images must be same-shaped 2-D arrays.")
    invalid = ~np.isfinite(a) | ~np.isfinite(b)
    if mask is not None:
        m = np.asarray(mask, bool)
        if m.shape != a.shape:
            raise ValueError("Mask shape must match images.")
        invalid |= m
    valid = ~invalid
    if valid.sum() == 0:
        raise ValueError("No valid overlapping pixels.")
    diff = a[valid] - b[valid]
    return {"valid_pixels": int(valid.sum()), "mean_difference": float(diff.mean()),
            "rms_difference": float(np.sqrt(np.mean(diff**2))),
            "correlation": float(np.corrcoef(a[valid], b[valid])[0, 1]) if valid.sum() > 1 else None}
