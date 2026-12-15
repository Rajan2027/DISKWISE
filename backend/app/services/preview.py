"""Display rendering only. The stored FITS is never modified."""
from __future__ import annotations

import io

import numpy as np
from astropy.visualization import AsinhStretch, ImageNormalize, MinMaxInterval, PercentileInterval, ZScaleInterval
from PIL import Image as PILImage

SCALINGS = {
    "zscale": lambda: ImageNormalize(interval=ZScaleInterval(), clip=True),
    "percentile": lambda: ImageNormalize(interval=PercentileInterval(99.0), clip=True),
    "minmax": lambda: ImageNormalize(interval=MinMaxInterval(), clip=True),
    "asinh": lambda: ImageNormalize(interval=PercentileInterval(99.5), stretch=AsinhStretch(0.1), clip=True),
}
CMAPS = ("gray", "inferno", "viridis", "plasma", "magma", "cividis", "turbo", "hot", "afmhot", "gist_heat",
         "bone", "copper", "cool", "coolwarm", "twilight")
_LIMIT_INTERVALS = {"zscale": lambda: ZScaleInterval(), "percentile": lambda: PercentileInterval(99.0),
                    "minmax": lambda: MinMaxInterval(), "asinh": lambda: PercentileInterval(99.5)}


def display_limits(img: np.ndarray, scaling: str) -> tuple[float, float]:
    """Black and white points that a named scaling would use for this image."""
    data = np.asarray(img, dtype=np.float64); finite = data[np.isfinite(data)]
    if not finite.size:
        raise ValueError("Image has no finite pixels")
    lo, hi = _LIMIT_INTERVALS[scaling]().get_limits(finite)
    return float(lo), float(hi)


def render_png(img: np.ndarray, scaling: str = "percentile", cmap: str = "inferno", max_size: int = 512,
               stretch: str | None = None, vmin: float | None = None, vmax: float | None = None) -> bytes:
    """Display only. With no stretch/cuts this is the original behaviour. Otherwise the black/white points come from
    vmin/vmax (custom cuts) or from the named scaling, and `stretch` (linear/log/sqrt/asinh) is applied between them."""
    import matplotlib
    cm = matplotlib.colormaps[cmap]
    if stretch is None and vmin is None:
        data = np.nan_to_num(img.astype(np.float64), nan=0.0, posinf=0.0, neginf=0.0)
        scaled = np.clip(np.asarray(SCALINGS[scaling]()(data)), 0, 1)
    else:
        from diskwise_core.visualization import stretch_image
        lo, hi = (vmin, vmax) if vmin is not None else display_limits(img, scaling)
        scaled = stretch_image(img, stretch or "linear", lo, hi)
    rgb = (cm(scaled)[..., :3] * 255).astype(np.uint8)[::-1]     # origin='lower'
    pil = PILImage.fromarray(rgb)
    if max(pil.size) > max_size:
        pil.thumbnail((max_size, max_size))
    buf = io.BytesIO()
    pil.save(buf, format="PNG")
    return buf.getvalue()
