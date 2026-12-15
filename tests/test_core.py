import numpy as np
import pytest
from astropy.io import fits

from diskwise_core import clustering, fits_io, morphology, preprocessing, splits, validation


def make_disk(n=128, r0=30, w=6, gap=None, cy=None, cx=None):
    y, x = np.indices((n, n))
    cy = (n - 1) / 2 if cy is None else cy
    cx = (n - 1) / 2 if cx is None else cx
    r = np.hypot(y - cy, x - cx)
    img = np.exp(-0.5 * ((r - r0) / w) ** 2)
    if gap:
        img *= 1 - 0.9 * np.exp(-0.5 * ((r - gap) / 2.0) ** 2)
    return img.astype(np.float32)


def write_fits(path, data, **hdr):
    h = fits.PrimaryHDU(data)
    for k, v in hdr.items():
        h.header[k] = v
    h.writeto(path, overwrite=True)


# ---- FITS ----
def test_load_5d_cube_and_metadata(tmp_path):
    data = np.random.rand(4, 1, 1, 64, 64).astype(">f4")
    write_fits(tmp_path / "a.fits", data, BUNIT="Jy/beam", CDELT2=-1e-6, BMAJ=1e-5)
    r = fits_io.load_fits(tmp_path / "a.fits", layer=0)
    assert r.image.shape == (64, 64) and r.image.dtype == np.float32
    assert r.original_shape == (4, 1, 1, 64, 64) and r.layer_used == 0
    assert r.metadata["bunit"] == "Jy/beam"
    assert r.metadata["pixel_scale_arcsec"] == pytest.approx(0.0036)
    assert any("wavelength_um" in w for w in r.warnings)       # missing metadata is flagged, not invented
    assert r.metadata["wavelength_um"] is None


def test_layer_out_of_range(tmp_path):
    write_fits(tmp_path / "a.fits", np.zeros((4, 64, 64), np.float32))
    with pytest.raises(fits_io.FitsError):
        fits_io.load_fits(tmp_path / "a.fits", layer=9)


def test_invalid_files(tmp_path):
    (tmp_path / "bad.fits").write_bytes(b"not a fits file")
    with pytest.raises(fits_io.FitsError):
        fits_io.load_fits(tmp_path / "bad.fits")
    write_fits(tmp_path / "nan.fits", np.full((64, 64), np.nan, np.float32))
    with pytest.raises(fits_io.FitsError):
        fits_io.load_fits(tmp_path / "nan.fits")


def test_nan_warning_and_original_untouched(tmp_path):
    d = np.random.rand(64, 64).astype(np.float32); d[0, :5] = np.nan
    write_fits(tmp_path / "a.fits", d)
    before = fits_io.file_sha256(tmp_path / "a.fits")
    r = fits_io.load_fits(tmp_path / "a.fits")
    assert np.isnan(r.image).sum() == 5 and any("NaN" in w for w in r.warnings)
    assert fits_io.file_sha256(tmp_path / "a.fits") == before


def test_duplicate_detection_by_content(tmp_path):
    d = np.random.rand(32, 32).astype(np.float32)
    write_fits(tmp_path / "a.fits", d); write_fits(tmp_path / "renamed.fits", d)
    assert fits_io.file_sha256(tmp_path / "a.fits") == fits_io.file_sha256(tmp_path / "renamed.fits")


# ---- preprocessing ----
def test_preprocess_shapes_range_and_provenance():
    raw = make_disk(600, 200, 30)
    for cfg in (preprocessing.legacy_config(), preprocessing.flux_preserving_config()):
        res = preprocessing.preprocess(raw, cfg)
        assert res.image.shape == (128, 128) and res.image.dtype == np.float32
        assert 0 <= res.image.min() and res.image.max() <= 1.0 + 1e-6
        assert res.params["target_size"] == 128
    assert preprocessing.preprocess(raw, preprocessing.flux_preserving_config()).scale_factor == pytest.approx(float(raw.max()))


def test_preprocess_handles_nan_and_constant():
    raw = make_disk(64); raw[3, 3] = np.nan
    assert np.isfinite(preprocessing.preprocess(raw).image).all()
    res = preprocessing.preprocess(np.ones((64, 64), np.float32))
    assert res.image.sum() == 0 and res.warnings


def test_flux_preserving_keeps_relative_flux():
    a = make_disk(256); b = a * 0.5
    ra = preprocessing.preprocess(a, preprocessing.flux_preserving_config()).image
    rb = preprocessing.preprocess(b, preprocessing.flux_preserving_config()).image
    assert np.allclose(ra, rb, atol=1e-5)   # per-image peak scaling removes absolute scale by design; shape identical


# ---- splits ----
def test_group_split_no_leakage():
    names = [f"planet{g}_{k:05d}_1250" for g in range(20) for k in range(3)]
    tr, te = splits.group_split(names, 0.25, seed=1)
    gt = set(np.array(splits.group_keys(names))[tr]); ge = set(np.array(splits.group_keys(names))[te])
    assert not gt & ge and len(tr) + len(te) == len(names)


def test_group_split_fails_closed_for_unmatched_names():
    names = ["planet1_0001.fits", "disk_a_0002.fits", "disk_a_0003.fits"]
    with pytest.raises(ValueError, match="did not match"):
        splits.group_split(names, 0.25, seed=1)


def test_group_split_rejects_invalid_fraction():
    with pytest.raises(ValueError, match="strictly between"):
        splits.group_split(["planet1_a", "planet2_a"], 1.0)


# ---- clustering ----
def blobs(n=60, d=16, sep=8.0, seed=0):
    rng = np.random.default_rng(seed)
    a = rng.normal(0, 1, (n, d)); b = rng.normal(0, 1, (n, d)); b[:, 0] += sep
    return np.vstack([a, b]), np.array([0] * n + [1] * n)


def test_clustering_recovers_blobs_and_reports_metrics():
    x, y = blobs()
    out = clustering.run_clustering(x, clustering.ClusterConfig(seed=3))
    assert out["metrics"]["n_clusters"] >= 2             # count comes from the algorithm
    ext = clustering.external_metrics(out["labels"], y)
    assert ext["ari"] > 0.8 and ext["purity"] > 0.9
    assert out["config"]["min_cluster_size"] == max(3, 120 // 15)
    assert "Internal metrics" in out["metrics"]["note"]


def test_metrics_undefined_for_single_cluster():
    m = clustering.internal_metrics(np.random.rand(30, 2), np.zeros(30, int), "umap")
    assert m["silhouette"] is None and m["n_clusters"] == 1


def test_external_metrics_perfect_and_permuted():
    y = np.array([0, 0, 1, 1, 2, 2])
    assert clustering.external_metrics(np.array([2, 2, 0, 0, 1, 1]), y)["ari"] == pytest.approx(1.0)


def test_stability_runs():
    x, _ = blobs(40)
    s = clustering.clustering_stability(x, seeds=(0, 1, 2))
    assert 0.8 <= s["pairwise_ari_mean"] <= 1.0


# ---- morphology ----
def test_center_estimate_and_offcenter_warning():
    img = make_disk(128, 30, 6, cy=85, cx=50)
    cy, cx, w = morphology.estimate_center(img)
    assert abs(cy - 85) < 1 and abs(cx - 50) < 1 and w


def test_zero_image_morphology_uses_finite_geometric_center():
    img = np.zeros((32, 48), dtype=np.float32)
    cy, cx, warnings = morphology.estimate_center(img)
    assert (cy, cx) == (15.5, 23.5) and warnings
    profile = morphology.radial_profile(img, n_bins=12)
    assert profile["center_yx"] == (15.5, 23.5)
    assert np.isfinite(profile["profile"]).all()   # zero-signal images yield finite zeros, not NaN
    assert np.isfinite(profile["r_pix"]).all()

def test_morphology_rejects_non_2d_input():
    with pytest.raises(ValueError, match="2D image"):
        morphology.estimate_center(np.zeros((2, 3, 4)))


def test_ring_and_gap_candidates():
    img = make_disk(128, 20, 5) + 0.8 * make_disk(128, 45, 5)
    img = img * (1 - 0.9 * np.exp(-0.5 * ((np.hypot(*(np.indices((128, 128)) - 63.5)) - 32) / 2.0) ** 2))
    rp = morphology.radial_profile(img, center=(63.5, 63.5), n_bins=60)
    cand = morphology.find_ring_gap_candidates(rp["r_pix"], rp["profile"])
    assert len(cand["ring_candidates_r"]) >= 2
    assert any(abs(g["r"] - 32) < 3 and g["depth"] > 0.5 for g in cand["gap_candidates"])
    assert "not evidence of planets" in cand["note"]


def test_deprojection_recovers_circular_profile():
    y, x = np.indices((128, 128)); cy = cx = 63.5
    inc = np.deg2rad(60)
    r = np.hypot(y - cy, (x - cx) / np.cos(inc))     # ellipse: major axis along y, minor along x
    img = np.exp(-0.5 * ((r - 30) / 3) ** 2)
    circ = morphology.radial_profile(img, center=(cy, cx))
    dep = morphology.radial_profile(img, center=(cy, cx), inclination_deg=60, pa_deg=0)
    assert np.nanmax(dep["profile"]) > np.nanmax(circ["profile"])      # ring is sharper when de-projected
    assert abs(dep["r_pix"][np.nanargmax(dep["profile"])] - 30) < 2
    assert circ["warnings"]


def test_physical_units_only_with_scale():
    rp = morphology.radial_profile(make_disk(64), center=(31.5, 31.5))
    assert rp["r_arcsec"] is None
    assert morphology.radial_profile(make_disk(64), center=(31.5, 31.5), pixel_scale_arcsec=0.01)["r_arcsec"] is not None


def test_bright_region_count_ignores_noise():
    rng = np.random.default_rng(0)
    img = rng.normal(0, 0.01, (128, 128)); img[40:50, 40:50] += 1.0; img[80:90, 80:90] += 1.0
    assert morphology.count_bright_regions(img) == 2


def test_legacy_features_flagged():
    f = morphology.compute_legacy_features(make_disk(128))
    assert "not physical" in f["units_note"] and f["peak_flux"] == pytest.approx(1.0, abs=1e-3)


# ---- validation ----
def test_rotation_consistency_detects_invariance_and_its_absence():
    imgs = np.stack([make_disk(64, 15 + i, 3) for i in range(5)])
    radial = lambda x: np.stack([morphology.radial_profile(i, center=(31.5, 31.5), n_bins=20)["profile"] for i in x])
    assert validation.rotation_consistency(radial, imgs)["overall_mean"] > 0.98
    pixels = lambda x: x.reshape(len(x), -1) * np.arange(64 * 64)   # position-dependent -> not invariant
    asym = np.stack([make_disk(64, 15, 3, cy=20, cx=20 + i) for i in range(5)])
    assert validation.rotation_consistency(pixels, asym)["overall_mean"] < 0.9


def test_hdbscan_sweep_reports_parameter_dependence():
    x, _ = blobs(40)
    out = clustering.hdbscan_sweep(x, clustering.ClusterConfig(seed=1), min_cluster_sizes=(4, 8), min_samples_list=[None, 3])
    assert len(out["rows"]) == 4 and out["baseline"]["n_clusters"] >= 2
    assert all(-1 <= r["ari_vs_baseline"] <= 1 for r in out["rows"]) and "Fixed embedding" in out["note"]
    with pytest.raises(ValueError):
        clustering.hdbscan_sweep(x, min_cluster_sizes=(500,))


# ---- augmentation preview ----
def test_augment_operations():
    from diskwise_core import augment
    img = make_disk(64, 15, 3, cy=20, cx=20)
    assert np.allclose(augment.augment(img), img)
    assert np.allclose(augment.augment(img, angle=360), img)
    assert np.allclose(augment.augment(img, hflip=True), img[:, ::-1]) and np.allclose(augment.augment(img, vflip=True), img[::-1])
    assert np.allclose(augment.augment(img, angle=180), img[::-1, ::-1], atol=0.05)
    a, b = augment.augment(img, noise_sigma=0.05, seed=1), augment.augment(img, noise_sigma=0.05, seed=1)
    assert np.array_equal(a, b) and not np.array_equal(a, augment.augment(img, noise_sigma=0.05, seed=2))
    assert augment.augment(img, brightness=1.5).max() <= 1.0 and augment.augment(img, noise_sigma=0.5).min() >= 0
    assert augment.augment(img, angle=90).shape == img.shape
