"""Generate synthetic ALMA-style protoplanetary disk FITS files for testing DiskWise.

Everything here is SYNTHETIC. The images are simple analytic models (smooth disks, gaps, rings, spirals,
cavities) with inclination, beam smoothing and noise. They are not ALMA observations and carry no physical
meaning beyond exercising the software. Requires only numpy and scipy (no astropy).

    python make_test_data.py [output_dir]
"""
from __future__ import annotations

import csv
import hashlib
import shutil
import sys
from pathlib import Path

import numpy as np
from scipy.ndimage import gaussian_filter

N = 192                         # image size for the bulk of the data (the real notebook data is 600 x 600)
CLASSES = ["smooth", "single_gap", "multi_ring", "spiral", "cavity"]
PIXEL_SCALE_DEG = 0.01 / 3600   # 0.01 arcsec per pixel
RESTFRQ_HZ = 299792458.0 / 1250e-6        # 1250 micron continuum, as in the notebook


# ----------------------------------------------------------------------------- minimal FITS writer
def _val(v) -> str:
    if isinstance(v, bool):
        return ("T" if v else "F").rjust(20)
    if isinstance(v, int):
        return str(v).rjust(20)
    if isinstance(v, float):
        return format(v, ".12E").rjust(20)
    s = str(v).replace("'", "''")
    return f"'{s:<8}'".ljust(20)


def _card(key: str, value=None, comment: str | None = None) -> str:
    if key in ("COMMENT", "HISTORY"):
        return f"{key:<8}{value}"[:80].ljust(80)
    text = f"{key:<8}= {_val(value)}"
    if comment:
        text += f" / {comment}"
    return text[:80].ljust(80)


def write_fits(path: Path, data: np.ndarray, header: dict | None = None, comments: list[str] | None = None) -> None:
    """Write a primary-HDU-only FITS file (BITPIX -32, big-endian). `data` axes are in numpy order."""
    header = header or {}
    cards = [_card("SIMPLE", True, "conforms to FITS standard"), _card("BITPIX", -32, "IEEE single precision"),
             _card("NAXIS", data.ndim)]
    for i, n in enumerate(reversed(data.shape), start=1):                 # FITS lists the fastest axis first
        cards.append(_card(f"NAXIS{i}", int(n)))
    cards.append(_card("EXTEND", True))
    for key, value in header.items():
        cards.append(_card(key, value))
    for c in comments or []:
        cards.append(_card("COMMENT", c))
    cards.append("END".ljust(80))
    head = "".join(cards)
    head += " " * (-len(head) % 2880)
    body = np.ascontiguousarray(data, dtype=">f4").tobytes()
    body += b"\0" * (-len(body) % 2880)
    path.write_bytes(head.encode("ascii") + body)


def std_header(obj: str, with_metadata: bool = True) -> dict:
    if not with_metadata:
        return {"OBJECT": obj}
    return {"OBJECT": obj, "TELESCOP": "SYNTHETIC", "BUNIT": "Jy/beam",
            "CDELT1": -PIXEL_SCALE_DEG, "CDELT2": PIXEL_SCALE_DEG, "CUNIT1": "deg", "CUNIT2": "deg",
            "BMAJ": 3 * PIXEL_SCALE_DEG, "BMIN": 2.5 * PIXEL_SCALE_DEG, "BPA": 20.0, "RESTFRQ": RESTFRQ_HZ}


COMMON_COMMENTS = ["Synthetic test image generated for DiskWise. Not an ALMA observation."]


# ----------------------------------------------------------------------------- disk model
def disk_structure(cls: str, rng: np.random.Generator) -> dict:
    """Physical-ish parameters shared by every snapshot of one 'planet'."""
    p = {"cls": cls, "r_in": rng.uniform(0.03, 0.08), "gaps": [], "spiral_amp": 0.0, "spiral_pitch": 0.0, "ring": 0.0}
    if cls == "single_gap":
        p["gaps"] = [(rng.uniform(0.30, 0.55), rng.uniform(0.03, 0.06), rng.uniform(0.6, 0.9))]
    elif cls == "multi_ring":
        centres = []
        while len(centres) < int(rng.integers(2, 4)):
            c = rng.uniform(0.2, 0.7)
            if all(abs(c - o) > 0.12 for o in centres):
                centres.append(c)
        p["gaps"] = [(c, rng.uniform(0.03, 0.05), rng.uniform(0.6, 0.85)) for c in sorted(centres)]
    elif cls == "spiral":
        p["spiral_amp"], p["spiral_pitch"] = rng.uniform(0.3, 0.5), rng.uniform(1.2, 2.4)
    elif cls == "cavity":
        p["r_in"], p["ring"] = rng.uniform(0.25, 0.35), rng.uniform(0.6, 1.0)
    return p


def render(p: dict, view_rng: np.random.Generator, n: int = N) -> tuple[np.ndarray, dict]:
    inc, pa = view_rng.uniform(0, 65), view_rng.uniform(0, 180)
    y, x = np.indices((n, n), dtype=float)
    dx, dy = x - (n - 1) / 2, y - (n - 1) / 2
    th = np.deg2rad(pa)
    xr, yr = dx * np.cos(th) + dy * np.sin(th), (-dx * np.sin(th) + dy * np.cos(th)) / np.cos(np.deg2rad(inc))
    R, phi = np.hypot(xr, yr) / (n / 2 * 0.85), np.arctan2(yr, xr)
    img = (R + 0.02) ** -0.8 * np.exp(-((R / 0.75) ** 4))
    img *= 1 / (1 + np.exp(-(R - p["r_in"]) / 0.012))                          # inner hole / cavity edge
    for c, w, d in p["gaps"]:
        img *= 1 - d * np.exp(-0.5 * ((R - c) / w) ** 2)
    if p["spiral_amp"]:
        window = np.exp(-0.5 * ((R - 0.4) / 0.25) ** 2)
        img *= 1 + p["spiral_amp"] * np.cos(2 * (phi - p["spiral_pitch"] * np.log(R + 0.05))) * window
    if p["ring"]:
        img *= 1 + p["ring"] * np.exp(-0.5 * ((R - p["r_in"] - 0.04) / 0.05) ** 2)
    img = np.clip(img, 0, None)
    img /= img.max()
    scale = 10 ** view_rng.uniform(-2.7, -1.7)                                   # Jy/beam
    img = gaussian_filter(img * scale, 1.5)                                       # beam smoothing
    noise_rel = view_rng.uniform(0.01, 0.03)
    img += view_rng.normal(0, noise_rel * img.max(), img.shape)
    return img.astype(np.float32), {"inclination_deg": round(inc, 1), "position_angle_deg": round(pa, 1), "noise_rel": round(noise_rel, 3)}


def make_planet_set(out: Path, planets: dict[int, str], snaps: int, rows: list, folder: str, seed_base: int) -> list[Path]:
    out.mkdir(parents=True, exist_ok=True)
    files = []
    used = set()
    for planet, cls in planets.items():
        params = disk_structure(cls, np.random.default_rng(seed_base + planet))
        for s in range(snaps):
            vr = np.random.default_rng((seed_base + planet) * 1000 + s)
            snap_id = int(vr.integers(10, 99999))
            while snap_id in used:
                snap_id += 1
            used.add(snap_id)
            img, meta = render(params, vr)
            name = f"planet{planet}_{snap_id:05d}_1250.fits"
            write_fits(out / name, img, std_header(f"SYNTH-planet{planet}"), COMMON_COMMENTS)
            rows.append({"folder": folder, "file": name, "planet_group": f"planet{planet}", "morphology_class": cls, **meta,
                         "shape": f"{N}x{N}", "expected_upload": "stored", "notes": ""})
            files.append(out / name)
    return files


# ----------------------------------------------------------------------------- main
def main(root: Path) -> None:
    if root.exists():
        shutil.rmtree(root)
    rows: list[dict] = []

    # 01 training: 15 planets (3 per class) x 4 snapshots = 60 images, grouped by planet id for the validation split
    train_planets = {k: CLASSES[k // 3] for k in range(15)}
    train_files = make_planet_set(root / "01_training_dataset", train_planets, 4, rows, "01_training_dataset", 100)

    # 02 held-out: different planet ids (never seen in training), all five classes present
    held_planets = {100 + k: CLASSES[c] for k, c in enumerate([0, 1, 2, 3, 4, 2])}
    make_planet_set(root / "02_heldout_dataset", held_planets, 4, rows, "02_heldout_dataset", 5000)

    # 03 leakage check: byte-identical copies of eight training files under new names
    leak = root / "03_leakage_check_copy"
    leak.mkdir(parents=True)
    for src in train_files[::4][:8]:
        dst = leak / f"copy_of_{src.name}"
        shutil.copyfile(src, dst)
        rows.append({"folder": "03_leakage_check_copy", "file": dst.name, "planet_group": "", "morphology_class": "(same as source)",
                     "inclination_deg": "", "position_angle_deg": "", "noise_rel": "", "shape": f"{N}x{N}",
                     "expected_upload": "stored", "notes": f"identical bytes to {src.name}"})

    # 04 new observations for the inference page
    inf = root / "04_new_observations_for_inference"
    inf.mkdir(parents=True)
    new_specs = [("new_smooth_01", "smooth"), ("new_gap_02", "single_gap"), ("new_rings_03", "multi_ring"),
                 ("new_spiral_04", "spiral"), ("new_cavity_05", "cavity")]
    for i, (name, cls) in enumerate(new_specs):
        img, meta = render(disk_structure(cls, np.random.default_rng(9000 + i)), np.random.default_rng(9100 + i))
        write_fits(inf / f"{name}.fits", img, std_header(f"SYNTH-{name}"), COMMON_COMMENTS)
        rows.append({"folder": "04_new_observations_for_inference", "file": f"{name}.fits", "planet_group": "", "morphology_class": cls,
                     **meta, "shape": f"{N}x{N}", "expected_upload": "stored", "notes": "inference input"})
    big, meta = render(disk_structure("cavity", np.random.default_rng(9200)), np.random.default_rng(9201), n=600)
    cube = np.zeros((4, 1, 1, 600, 600), np.float32)                     # the notebook's layout: only layer 0 is the image
    cube[0, 0, 0] = big
    write_fits(inf / "new_alma_layout_06.fits", cube, std_header("SYNTH-alma-layout"), COMMON_COMMENTS + ["Original layout: 4 x 1 x 1 x 600 x 600, layer 0 holds the image."])
    rows.append({"folder": "04_new_observations_for_inference", "file": "new_alma_layout_06.fits", "planet_group": "", "morphology_class": "cavity",
                 **meta, "shape": "4x1x1x600x600", "expected_upload": "stored", "notes": "warning: multi-plane data, using plane 0"})
    nan_img, meta = render(disk_structure("single_gap", np.random.default_rng(9300)), np.random.default_rng(9301))
    yy, xx = np.indices(nan_img.shape)
    nan_img[np.hypot(yy - 40, xx - 150) < 22] = np.nan                       # a masked patch
    write_fits(inf / "new_with_nan_07.fits", nan_img, std_header("SYNTH-nan-patch"), COMMON_COMMENTS)
    rows.append({"folder": "04_new_observations_for_inference", "file": "new_with_nan_07.fits", "planet_group": "", "morphology_class": "single_gap",
                 **meta, "shape": f"{N}x{N}", "expected_upload": "stored", "notes": "warning: part of the pixels are NaN"})
    write_fits(inf / "new_zero_flux_08.fits", np.zeros((N, N), np.float32), std_header("SYNTH-zero-flux"), COMMON_COMMENTS)
    rows.append({"folder": "04_new_observations_for_inference", "file": "new_zero_flux_08.fits", "planet_group": "", "morphology_class": "(blank)",
                 "inclination_deg": "", "position_angle_deg": "", "noise_rel": "", "shape": f"{N}x{N}", "expected_upload": "stored",
                 "notes": "all zeros: flux-fraction measurements are undefined and show as a dash"})

    # 05 upload validation cases
    val = root / "05_upload_validation_cases"
    val.mkdir(parents=True)

    def case(name: str, expected: str, notes: str, shape: str) -> None:
        rows.append({"folder": "05_upload_validation_cases", "file": name, "planet_group": "", "morphology_class": "", "inclination_deg": "",
                     "position_angle_deg": "", "noise_rel": "", "shape": shape, "expected_upload": expected, "notes": notes})

    a, _ = render(disk_structure("single_gap", np.random.default_rng(9400)), np.random.default_rng(9401))
    write_fits(val / "ok_complete_metadata.fits", a, std_header("SYNTH-ok"), COMMON_COMMENTS)
    case("ok_complete_metadata.fits", "stored", "no warnings expected", f"{N}x{N}")
    write_fits(val / "ok_missing_metadata.fits", a * 1.05, std_header("SYNTH-nometa", with_metadata=False), COMMON_COMMENTS)
    case("ok_missing_metadata.fits", "stored", "warnings: missing units, pixel scale, wavelength and beam", f"{N}x{N}")
    layer0, _ = render(disk_structure("cavity", np.random.default_rng(9410)), np.random.default_rng(9411))
    layer1, _ = render(disk_structure("multi_ring", np.random.default_rng(9420)), np.random.default_rng(9421))
    write_fits(val / "ok_multiplane_cube.fits", np.stack([layer0, layer1, np.random.default_rng(1).normal(0, 1e-4, (N, N)).astype(np.float32)]),
               std_header("SYNTH-cube"), COMMON_COMMENTS + ["3 planes: 0 = cavity disk, 1 = multi-ring disk, 2 = noise only."])
    case("ok_multiplane_cube.fits", "stored", "warning: multi-plane data; use 'FITS plane' 1 when preprocessing to get the ring disk", f"3x{N}x{N}")
    cube = np.zeros((4, 1, 1, 600, 600), np.float32)
    cube[0, 0, 0] = big
    write_fits(val / "ok_original_alma_layout.fits", cube * 0.9, std_header("SYNTH-alma-layout2"), COMMON_COMMENTS)
    case("ok_original_alma_layout.fits", "stored", "the notebook's 4x1x1x600x600 layout; warning: multi-plane data, using plane 0", "4x1x1x600x600")
    nan2 = a.copy()
    nan2[:30, :] = np.nan
    write_fits(val / "ok_with_nan_pixels.fits", nan2, std_header("SYNTH-nan"), COMMON_COMMENTS)
    case("ok_with_nan_pixels.fits", "stored", "warning: about 16% of pixels are NaN", f"{N}x{N}")
    shutil.copyfile(val / "ok_complete_metadata.fits", val / "ok_complete_metadata_duplicate.fits")
    case("ok_complete_metadata_duplicate.fits", "duplicate", "identical bytes to ok_complete_metadata.fits; reported as duplicate, not stored twice", f"{N}x{N}")
    (val / "reject_not_a_fits_file.fits").write_text("This is plain text with a .fits extension.\n")
    case("reject_not_a_fits_file.fits", "rejected", "content is validated, not the extension", "text")
    (val / "reject_empty.fits").write_bytes(b"")
    case("reject_empty.fits", "rejected", "Empty file", "0 bytes")
    write_fits(val / "reject_too_small.fits", np.ones((8, 8), np.float32), std_header("SYNTH-small"))
    case("reject_too_small.fits", "rejected", "Image too small (minimum 16 pixels per side)", "8x8")
    write_fits(val / "reject_all_nan.fits", np.full((N, N), np.nan, np.float32), std_header("SYNTH-allnan"))
    case("reject_all_nan.fits", "rejected", "Image contains no finite pixels", f"{N}x{N}")
    write_fits(val / "reject_4d_unsupported.fits", np.ones((2, 2, 32, 32), np.float32), std_header("SYNTH-4d"))
    case("reject_4d_unsupported.fits", "rejected", "Unsupported data shape after squeeze", "2x2x32x32")
    (val / "reject_wrong_extension.txt").write_text("not a FITS file\n")
    case("reject_wrong_extension.txt", "rejected", "Unsupported extension (the browser also filters this one before upload)", "text")

    with open(root / "manifest.csv", "w", newline="") as fh:
        cols = ["folder", "file", "planet_group", "morphology_class", "inclination_deg", "position_angle_deg", "noise_rel", "shape", "expected_upload", "notes"]
        w = csv.DictWriter(fh, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    print(f"wrote {len(rows)} files under {root}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else Path("diskwise_test_data"))
