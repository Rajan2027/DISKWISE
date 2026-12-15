"""Safe WCS helper functions; returns None when headers are insufficient."""
from astropy.wcs import WCS

def pixel_to_world(header, x, y):
    try:
        w=WCS(header)
        if not w.has_celestial: return None
        ra,dec=w.celestial.pixel_to_world_values(float(x),float(y))
        return {"ra_deg":float(ra),"dec_deg":float(dec)}
    except Exception: return None

def wcs_summary(header):
    """Celestial WCS description, or {"available": False} when the header has none."""
    try:
        w = WCS(header)
        if not w.has_celestial:
            return {"available": False}
        cel = w.celestial
        return {"available": True, "axes": [str(n) for n in cel.world_axis_names], "ctype": [str(c) for c in cel.wcs.ctype],
                "cunit": [str(u) for u in cel.wcs.cunit], "pixel_shape": list(w.pixel_shape) if w.pixel_shape else None}
    except Exception:
        return {"available": False}
