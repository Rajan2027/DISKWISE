import hashlib, re, sys
from pathlib import Path
import numpy as np

def parse(path):
    raw = Path(path).read_bytes()
    if len(raw) == 0 or len(raw) % 2880: raise ValueError("size is not a multiple of 2880 bytes")
    cards, pos, end = [], 0, False
    while not end:
        block = raw[pos:pos+2880].decode("ascii"); pos += 2880
        for i in range(0, 2880, 80):
            c = block[i:i+80]
            if c.startswith("END") and not c[3:].strip(): end = True; break
            cards.append(c)
    hdr = {}
    for c in cards:
        k = c[:8].strip()
        if k in ("COMMENT", "HISTORY", ""): continue
        if c[8:10] != "= ": raise ValueError(f"bad value indicator in card {c!r}")
        v = c[10:].split(" / ")[0].strip()
        hdr[k] = v.strip("'").strip() if v.startswith("'") else (v == "T" if v in "TF" and len(v) == 1 else float(v))
    assert list(hdr)[:3] == ["SIMPLE", "BITPIX", "NAXIS"], list(hdr)[:3]
    nax = int(hdr["NAXIS"]); dims = [int(hdr[f"NAXIS{i}"]) for i in range(1, nax + 1)]
    shape = tuple(reversed(dims)); n = int(np.prod(shape))
    data = np.frombuffer(raw[pos:pos + 4*n], dtype=">f4").reshape(shape)
    if len(raw) - pos != 4*n + (-4*n % 2880): raise ValueError("data block length mismatch")
    return hdr, data

def app_rules(path):
    """Mirror of diskwise_core.fits_io.load_fits decisions, using the independent parser."""
    try: hdr, data = parse(path)
    except Exception as e: return "rejected", f"Not a readable FITS file: {e}"
    d = np.squeeze(data)
    if d.ndim == 3: img, warns = d[0], ["multi-plane"]
    elif d.ndim == 2: img, warns = d, []
    else: return "rejected", f"Unsupported data shape after squeeze: {d.shape}"
    if min(img.shape) < 16: return "rejected", f"Image too small: {img.shape}"
    fin = np.isfinite(img)
    if not fin.any(): return "rejected", "no finite pixels"
    if fin.mean() < 1: warns.append(f"{100*(1-fin.mean()):.0f}% NaN")
    for k in ("BUNIT", "CDELT2", "RESTFRQ", "BMAJ"):
        if k not in hdr: warns.append(f"missing {k}")
    return "stored", "; ".join(warns) or "-"

root = Path(sys.argv[1]); bad = 0; n = 0
for p in sorted(root.rglob("*.fits")):
    if p.stat().st_size == 0 or "reject_not_a_fits" in p.name:
        continue
    try: parse(p); n += 1
    except Exception as e: bad += 1; print("PARSE FAIL", p.name, e)
print(f"independent parser: {n} files parsed, {bad} failures (intentional rejects skipped)")
# every file in the main sets must load under the app's rules with no rejection
for folder in ("01_training_dataset", "02_heldout_dataset", "03_leakage_check_copy", "04_new_observations_for_inference"):
    res = [app_rules(p)[0] for p in sorted((root/folder).glob("*.fits"))]
    print(f"{folder}: {res.count('stored')}/{len(res)} would be stored")
print("\nvalidation cases (expected vs rules re-implemented from the app code):")
import csv
rows = {r["file"]: r for r in csv.DictReader(open(root/"manifest.csv")) if r["folder"] == "05_upload_validation_cases"}
seen = {}
for p in sorted((root/"05_upload_validation_cases").iterdir()):
    if p.suffix.lower() not in (".fits", ".fit", ".fts"): status, why = "rejected", "unsupported extension"
    elif p.stat().st_size == 0: status, why = "rejected", "Empty file"
    else:
        h = hashlib.sha256(p.read_bytes()).hexdigest()
        if h in seen: status, why = "duplicate", f"identical to {seen[h]}"
        else: seen[h] = p.name; status, why = app_rules(p)
    exp = rows[p.name]["expected_upload"]
    print(f"  {'OK ' if status == exp else 'MISMATCH'} {p.name:42s} expected={exp:9s} got={status:9s} {why[:70]}")
    bad += status != exp
# leakage copies are byte-identical to training files
tr = {hashlib.sha256(p.read_bytes()).hexdigest() for p in (root/"01_training_dataset").glob("*.fits")}
lk = [hashlib.sha256(p.read_bytes()).hexdigest() in tr for p in (root/"03_leakage_check_copy").glob("*.fits")]
ho = [hashlib.sha256(p.read_bytes()).hexdigest() in tr for p in (root/"02_heldout_dataset").glob("*.fits")]
print(f"\nleakage copies matching training bytes: {sum(lk)}/{len(lk)}; held-out files matching training bytes: {sum(ho)}/{len(ho)} (must be 0)")
names = [p.name for p in (root/"01_training_dataset").glob("*.fits")]
print("training names match ^(planet\\d+)_ :", all(re.match(r"^(planet\d+)_", s) for s in names), "| groups:", len({re.match(r'^(planet\d+)_', s).group(1) for s in names}))
print("RESULT:", "ALL CHECKS PASSED" if bad == 0 and sum(lk) == len(lk) and sum(ho) == 0 else "PROBLEMS FOUND")
