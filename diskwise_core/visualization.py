"""Display-only image stretching utilities. Input arrays are never modified."""
from __future__ import annotations
import numpy as np

STRETCHES = ("linear", "log", "sqrt", "asinh")

def stretch_image(image, stretch="linear", vmin=None, vmax=None):
    arr = np.asarray(image, dtype=np.float64)
    finite = arr[np.isfinite(arr)]
    if finite.size == 0: raise ValueError("Image has no finite pixels")
    lo = float(np.min(finite) if vmin is None else vmin)
    hi = float(np.max(finite) if vmax is None else vmax)
    if not np.isfinite(lo) or not np.isfinite(hi) or hi <= lo: raise ValueError("Invalid display range")
    x = np.clip((np.nan_to_num(arr, nan=lo, posinf=hi, neginf=lo)-lo)/(hi-lo), 0, 1)
    if stretch == "linear": out=x
    elif stretch == "sqrt": out=np.sqrt(x)
    elif stretch == "log": out=np.log1p(1000*x)/np.log1p(1000)
    elif stretch == "asinh": out=np.arcsinh(10*x)/np.arcsinh(10)
    else: raise ValueError(f"Unknown stretch: {stretch}")
    return np.clip(out,0,1).astype(np.float32)

def sigma_clipped_summary(values, sigma: float = 3.0, maxiters: int = 5) -> dict:
    """Mean, median and standard deviation after iterative sigma clipping (astropy), with how many pixels were rejected."""
    from astropy.stats import sigma_clip
    v = np.asarray(values, dtype=np.float64).ravel(); v = v[np.isfinite(v)]
    if not v.size: raise ValueError("No finite pixels")
    clipped = sigma_clip(v, sigma=sigma, maxiters=maxiters, masked=True)
    kept = v[~np.ma.getmaskarray(clipped)]
    if not kept.size: kept = v
    return {"sigma": float(sigma), "maxiters": int(maxiters), "mean": float(kept.mean()), "median": float(np.median(kept)),
            "std": float(kept.std()), "n_kept": int(kept.size), "n_clipped": int(v.size - kept.size)}

def region_statistics(image, x0: int, y0: int, x1: int, y1: int) -> dict:
    """Statistics of image[y0:y1, x0:x1] (x = column, y = row, 0-based, upper bounds exclusive)."""
    a = np.asarray(image, dtype=np.float64); h, w = a.shape
    if not (0 <= x0 < x1 <= w and 0 <= y0 < y1 <= h):
        raise ValueError(f"Region must satisfy 0 <= x0 < x1 <= {w} and 0 <= y0 < y1 <= {h}.")
    box = a[y0:y1, x0:x1]; f = box[np.isfinite(box)]
    if not f.size: raise ValueError("The region has no finite pixels")
    return {"n_pixels": int(box.size), "n_finite": int(f.size), "min": float(f.min()), "max": float(f.max()), "mean": float(f.mean()),
            "median": float(np.median(f)), "std": float(f.std()), "sum": float(f.sum()), "sigma_clipped": sigma_clipped_summary(f)}

def neighbourhood(image, x: int, y: int, half: int = 1) -> dict:
    """(2*half+1)^2 window centred on (x, y); rows are listed top (high y) to bottom as in the viewer. Off-image or non-finite -> None."""
    a = np.asarray(image, dtype=np.float64); h, w = a.shape
    rows = []
    for yy in range(y + half, y - half - 1, -1):
        rows.append([float(a[yy, xx]) if 0 <= xx < w and 0 <= yy < h and np.isfinite(a[yy, xx]) else None for xx in range(x - half, x + half + 1)])
    vals = np.array([v for r in rows for v in r if v is not None], dtype=np.float64)
    st = {"mean": float(vals.mean()), "std": float(vals.std()), "min": float(vals.min()), "max": float(vals.max())} if vals.size else None
    return {"half_width": half, "x_range": [x - half, x + half], "y_range": [y - half, y + half], "values": rows, "n_finite": int(vals.size), "statistics": st}

def intensity_histogram(image, bins: int = 128) -> dict:
    """Histogram of finite pixels over the 0.1-99.9 percentile range (outliers are counted, not drawn)."""
    a = np.asarray(image, dtype=np.float64); f = a[np.isfinite(a)]
    if not f.size: raise ValueError("Image has no finite pixels")
    lo, hi = (float(v) for v in np.percentile(f, [0.1, 99.9]))
    if hi <= lo: lo, hi = float(f.min()), float(f.max())
    if hi <= lo: hi = lo + 1.0
    counts, edges = np.histogram(f, bins=bins, range=(lo, hi))
    return {"edges": edges.tolist(), "counts": counts.astype(int).tolist(), "n_finite": int(f.size), "n_below_range": int((f < lo).sum()),
            "n_above_range": int((f > hi).sum()), "range": [lo, hi], "min": float(f.min()), "max": float(f.max())}

def image_statistics(image):
    a=np.asarray(image,dtype=np.float64); f=a[np.isfinite(a)]
    if not f.size: raise ValueError("Image has no finite pixels")
    return {"sigma_clipped":sigma_clipped_summary(f),"shape":list(a.shape),"finite_fraction":float(f.size/a.size),"min":float(f.min()),"max":float(f.max()),"mean":float(f.mean()),"median":float(np.median(f)),"std":float(f.std()),"mad":float(np.median(np.abs(f-np.median(f)))),"p01":float(np.percentile(f,1)),"p99":float(np.percentile(f,99))}
