# DiskWise — synthetic test data

**Everything in this folder is synthetic.** The images are simple analytic models of protoplanetary disks (smooth disk, single gap, several rings, spiral, large cavity) with random inclination, beam smoothing and noise. They are **not ALMA observations**, carry no physical meaning, and must not be presented as real data. They exist so you can exercise every feature of the app.

They follow the real project's conventions (from the `ALMA_Disk_Clustering` notebook): file names `planet<N>_<id>_1250.fits`, a 1250 µm rest frequency, `Jy/beam` units, and, for two files, the notebook's original cube layout of 4 × 1 × 1 × 600 × 600 where only layer 0 holds the image. The bulk of the files are 192 × 192 to keep this download small. `class_examples.png` shows one example per morphology.

## What is in the folder

| Folder | Files | Purpose |
|---|---|---|
| `01_training_dataset` | 60 | 15 "planets" × 4 snapshots, 3 planets per morphology class. Names match the default validation-split pattern `^(planet\d+)_`, so images of one planet stay on one side of the split. |
| `02_heldout_dataset` | 24 | 6 different planets (`planet100`–`planet105`), all five classes present. Never seen in training: the independent test set. |
| `03_leakage_check_copy` | 8 | Byte-identical copies of eight training files under new names. Used to prove the held-out check detects leakage. |
| `04_new_observations_for_inference` | 8 | Inputs for New-data inference: five normal files, one in the original 4×1×1×600×600 layout, one with a masked (NaN) patch, one all-zero image. |
| `05_upload_validation_cases` | 12 | Good, borderline and deliberately broken files for upload validation. Expected outcome per file is below. |
| `manifest.csv` | – | Ground truth for every file: planet group, morphology class, inclination, position angle, noise level, shape, expected upload outcome. |
| `tools/` | – | `make_test_data.py` regenerates everything (needs numpy and scipy only); `check_fits.py` re-verifies the files. |

## How these files were checked (and what was not)

- The FITS files were written by a small writer in `make_test_data.py` and read back with an independent parser: every file in folders 01–04 and every "ok" file in 05 parsed correctly, and the data matched what was written.
- The app's acceptance rules (extension, empty file, content, minimum size, finite pixels, shape, duplicates) were re-implemented in `check_fits.py` from the app's source. All 12 validation cases come out as listed in the next table.
- **Not done:** I could not open the files with astropy or run the app in my environment. If any file in folders 01–04 is rejected as "Not a readable FITS file", tell me which one.
- Whether the autoencoder and clustering recover the five morphologies is **not** known. The classes look clearly different by eye, but I have not run your model on them. Treat the number and purity of clusters as a result to observe, not a promised outcome.

## Upload validation cases (folder 05)

Upload them together into one dataset, in alphabetical order (the order a file picker gives).

| File | Expected result | Why |
|---|---|---|
| `ok_complete_metadata.fits` | stored, no warnings | complete header |
| `ok_complete_metadata_duplicate.fits` | **duplicate** | identical bytes to the file above; not stored twice |
| `ok_missing_metadata.fits` | stored, warnings | missing units, pixel scale, wavelength and beam |
| `ok_multiplane_cube.fits` | stored, warning "multi-plane data, using plane 0" | 3 planes: 0 = cavity disk, 1 = ring disk, 2 = noise |
| `ok_original_alma_layout.fits` | stored, same multi-plane warning | the notebook's 4×1×1×600×600 layout |
| `ok_with_nan_pixels.fits` | stored, warning about the share of NaN pixels | about 16% masked |
| `reject_4d_unsupported.fits` | rejected | unsupported shape after squeezing |
| `reject_all_nan.fits` | rejected | no finite pixels |
| `reject_empty.fits` | rejected | empty file |
| `reject_not_a_fits_file.fits` | rejected | text with a `.fits` extension; content decides, not the name |
| `reject_too_small.fits` | rejected | 8 × 8, below the 16-pixel minimum |
| `reject_wrong_extension.txt` | rejected | the browser filters this one before upload and says so |

## Feature-by-feature test plan

Run these in order; each step feeds the next. Use small settings first (image size 64 or 128, 15–30 epochs, latent 32) so training is quick on a CPU.

**1. Upload and datasets**
1. Datasets → New dataset: name `Synthetic training`, source **Synthetic**, provenance `DiskWise synthetic test set`. Choose all 60 files of `01_training_dataset`. Expect 60 stored.
2. Create a second dataset `Upload validation cases` and upload folder 05. Compare every result with the table above. Open the dataset to see the warnings on the image list.
3. Try the search box, open an image, and use Delete dataset on `Upload validation cases` (you should get a confirmation dialog).

**2. Image viewer and profile**
Open any training image: try the scaling and colour map, download the original. Open **Profile** on a `planet6_…` file (multi-ring) and a `planet12_…` file (cavity): check whether ring and gap candidates are listed. They are profile-based candidates only, and the detector is simple, so it may miss faint ones. Try the compare option with another image id.

**3. Preprocessing**
On the `Synthetic training` dataset run preprocessing twice: legacy at 128 px, and flux-preserving at 128 px. Check the two runs under Models & pipeline and Analysis history. For the plane option, upload `ok_multiplane_cube.fits` into a scratch dataset and run preprocessing with plane 1: the result should show the ring disk instead of the cavity.

**4. Training, features, clustering**
1. Models & pipeline → Train, with validation fraction 0.2 and the default group pattern. The model table's Train/val column should show a non-zero validation count. (Validation → checklist: "Simulation-level train/validation split" should turn completed.)
2. Extract features, then Cluster with "Also run seed-stability check" ticked (use both 2D and 3D once).
3. Cluster explorer: select clusters, open details, compare two clusters, write an annotation and save it.

**5. Validation**
- Run all four robustness experiments, then the parameter sweep with sizes `3, 5, 8, 12`.
- Comparison with known simulation properties: keep the default pattern `^(planet\d+)_`. That gives 15 reference groups (one per planet), so ARI will be low even when the grouping is sensible because there are more planets than classes; compare purity and NMI. The truth by *morphology class* is in `manifest.csv`.

**6. Independent test dataset (held-out)**
1. Create `Held-out` (source Synthetic), upload `02_heldout_dataset`, preprocess it **at the same image size as your model**.
2. Validation → Held-out dataset evaluation: choose the model and that run. Expect "none" shared with training. The checklist row turns completed.
3. Create `Leakage check`, upload `03_leakage_check_copy`, preprocess at the same size, and run the held-out evaluation again: it should report **8 also in training data** with a warning.
4. Try choosing a run from the training dataset itself: it is not offered, and the server refuses it.

**7. New-data inference**
Choose your clustering run and add the eight files of `04_new_observations_for_inference`. Expect eight rows. `new_zero_flux_08` should show dashes for the flux fractions; `new_with_nan_07` and `new_alma_layout_06` should carry warnings.

**8. Reports, jobs, account**
- Reports: download PDF, HTML, JSON, CSV and PNG for the clustering run.
- Analysis history: start a training with a large number of epochs (for example 300) and **Cancel** it; Re-run a finished job; Delete one (confirmation dialog).
- Account & security: sign in from a second browser and revoke that session.

**9. The "Real ALMA data evaluation" checklist row**
It completes only when a clustering run exists on a dataset whose source is **Observed**. There is no real ALMA data here. If you only want to see the row change, make a throwaway dataset with source Observed, put `Synthetic data marked Observed for a software test, delete afterwards` in the provenance field, and delete it when done, because otherwise it would make the checklist misleading.

## Regenerating

```
python tools/make_test_data.py my_output_folder
python tools/check_fits.py my_output_folder
```
