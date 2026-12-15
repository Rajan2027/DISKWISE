# ALMA Disk Clustering Notebook → DISKWISE

## 1. Introduction

This document explains how the original 51-page `ALMA_Disk_Clustering` notebook has been converted into the DISKWISE application.

It covers:
- Features already implemented.
- How each notebook feature works in DISKWISE.
- Important scientific differences.
- Data security and reproducibility.
- Testing and validation still required.

The main goal is to make the notebook's scientific workflow available through an easy-to-use application.

## 2. Notebook Workflow Coverage

The following table explains how each notebook feature is implemented in DISKWISE.

| Notebook Feature | DISKWISE Implementation | Explanation |
|---|---|---|
| FITS file loading | `diskwise_core/fits_io.py` | Loads FITS images, preserves original files and records available metadata. |
| Image plane selection | Dataset upload | Records which image plane is selected. Plane 0 is the default, but must be verified. |
| Image normalization | `diskwise_core/preprocessing.py` | Supports ZScale, percentile and min-max normalization. |
| Background subtraction | `diskwise_core/preprocessing.py` | Removes background noise using Gaussian filtering. |
| Image resizing | Preprocessing configuration | Resizes images to 128 × 128 pixels. |
| Data augmentation | `diskwise_core/augmentation.py` | Supports rotation, flipping, noise and brightness changes. |
| Autoencoder | `diskwise_core/model.py` | Extracts important image features using a Convolutional Autoencoder. |
| Training loss | `diskwise_core/training.py` | Uses MSE loss combined with gradient loss. |
| Model training | Models & Pipeline | Tracks training loss, validation loss and model checkpoints. |
| Feature extraction | `diskwise_core/inference.py` | Extracts 128-dimensional image features. |
| PCA | `diskwise_core/clustering.py` | Reduces the number of extracted feature dimensions. |
| UMAP 2D and 3D | `diskwise_core/clustering.py` | Visualizes similarities between images in two and three dimensions. |
| HDBSCAN clustering | `diskwise_core/clustering.py` | Automatically groups similar images and identifies noise points. |
| Cluster exploration | Cluster Explorer | Displays cluster members, images and membership strengths. |
| Morphology analysis | `diskwise_core/morphology.py` | Calculates eight image morphology measurements. |
| Cluster statistics | Cluster Explorer | Displays mean, standard deviation and median measurements. |
| Radial profiles | `diskwise_core/morphology.py` | Calculates radial intensity profiles for individual images and clusters. |
| Ring and gap analysis | `find_ring_gap_candidates` | Identifies possible rings and gaps using intensity peaks and minima. |
| Cluster mean images | Cluster Explorer | Displays average and median images for each cluster. |
| Dashboard and reports | Dashboard and Report Center | Displays analysis results and generates reports. |
| CSV export | Feature and report endpoints | Exports analysis measurements and results. |
| Model saving | Model checkpoints | Saves trained models and clustering configurations. |
| Clustering state | Private fitted clustering artifact | Saves PCA, UMAP and HDBSCAN transformations for future inference. |
| New FITS inference | New-data Inference | Processes new FITS images and assigns them to existing clusters. |

## 3. Important Scientific Differences

DISKWISE intentionally avoids making scientific claims that cannot be confirmed by the implemented algorithms.

### 3.1 Cluster Names

**Original notebook:** Uses descriptions such as:
- No planet.
- One planet candidate.
- Multiple planet candidates.

**DISKWISE:** Uses simple names such as Cluster 0 and Cluster 1.

Researchers can add their own annotations.

**Reason:** Clustering identifies similarities between images. It cannot independently confirm the presence of planets.

### 3.2 Total Flux and Peak Flux

The original notebook calculates total flux and peak flux after image normalization and background subtraction.

DISKWISE identifies these as processed-image measurements rather than calibrated astronomical flux.

**Reason:** Per-image normalization changes the original intensity scale.

### 3.3 Ring Fraction

The notebook calculates ring fraction using a fixed radial region between 30% and 70% of the image radius.

This measurement does not automatically detect rings.

### 3.4 Bright Region Count

The notebook counts connected bright regions using an intensity threshold.

These regions should not be interpreted as confirmed planets or rings.

### 3.5 Left-Right Asymmetry

The notebook compares the left and right halves of an image.

This is a basic asymmetry measurement, not a complete spiral-arm or azimuthal Fourier analysis.

### 3.6 Radial Profiles

Average radial profiles can hide small gaps or structures.

Researchers should also inspect individual image profiles and consider image geometry and measurement uncertainty.

### 3.7 Physical Categories

The notebook describes five physical categories, but these are scientific interpretations rather than five automatically discovered clusters.

The reported notebook result contains two clusters.

### 3.8 New-Data Inference

The notebook demonstrates inference using five images that were also present in the training data.

DISKWISE supports uploading new FITS files and assigning them to existing clusters.

However, independent testing is still required to prove that the model works on unseen data.

### 3.9 Membership Strength

HDBSCAN membership strength indicates how strongly an image belongs to a cluster.

It is not a calibrated probability of finding a planet or identifying a physical class.

## 4. Data Security and Reproducibility

DISKWISE includes several measures to protect research data and maintain reproducibility.

### Data Protection

- Original FITS files are stored separately from processed images.
- Uploaded datasets are checked using content hashes.
- Duplicate files can be identified through their hashes.
- Research data APIs check dataset ownership.

### Model Protection

- Training settings and preprocessing configurations are saved.
- New model checkpoints receive unique server-generated identifiers.
- Existing model checkpoints are not silently overwritten.
- Saved PCA, UMAP and HDBSCAN transformations are used for consistent inference.
- User-uploaded pickle files are never accepted.

### Background Processing

Currently, background jobs run inside the application process.

For larger production deployments with multiple workers, a durable job queue and shared private storage should be introduced.

## 5. Validation Still Required

The following tasks must be completed before considering the application fully validated.

### 5.1 Backend Testing

- Install all required Python packages.
- Run the complete backend test suite.
- Verify API functionality.
- Check authentication and data ownership.
- Test FITS uploads and preprocessing.
- Verify model training and inference.

### 5.2 Frontend Testing

- Run frontend type checking.
- Execute component tests.
- Check all application pages.
- Test API communication.
- Run the production build.

### 5.3 Model Performance Testing

- Execute full-scale model training.
- Measure CPU and GPU performance.
- Check memory usage.
- Verify checkpoint saving and loading.
- Test inference with new FITS images.

### 5.4 Scientific Validation

- Use an independent simulation test dataset.
- Separate training and testing data by source simulation.
- Compare predictions against known simulation parameters.
- Test different image resolutions and noise levels.
- Evaluate the model using real ALMA observations with comparable resolution and noise.

### 5.5 FITS Metadata Verification

For every scientific dataset, verify:

- Beam information.
- Pixel scale.
- Observing wavelength.
- Physical units.
- Inclination.
- Position angle (PA).
- Correct FITS image plane.

Do not assume that all FITS files contain the same metadata or image structure.

## 6. Final Development Checklist

| Task | Status |
|---|---|
| FITS loading | Implemented |
| Image preprocessing | Implemented |
| Data augmentation | Implemented |
| Convolutional Autoencoder | Implemented |
| Model training | Implemented |
| Feature extraction | Implemented |
| PCA | Implemented |
| UMAP 2D and 3D | Implemented |
| HDBSCAN clustering | Implemented |
| Morphology analysis | Implemented |
| Radial profile analysis | Implemented |
| Ring and gap candidates | Implemented |
| Cluster exploration | Implemented |
| Reports and exports | Implemented |
| Saved clustering state | Implemented |
| New-data inference | Implemented |
| Complete application testing | Pending validation |
| Independent simulation testing | Pending validation |
| Real ALMA data validation | Pending validation |

## 7. Conclusion

DISKWISE converts the original ALMA Disk Clustering notebook into a more complete application.

It provides an integrated workflow for:

1. Uploading astronomical FITS images.
2. Preprocessing and preparing images.
3. Training a Convolutional Autoencoder.
4. Extracting image features.
5. Reducing feature dimensions using PCA and UMAP.
6. Grouping similar images using HDBSCAN.
7. Analysing cluster morphology and radial profiles.
8. Identifying candidate ring and gap structures.
9. Generating scientific reports.
10. Applying saved clustering models to new FITS data.

The application also introduces data management, authentication, validation tools, reproducibility features and new-data inference.

**Scientific responsibility:** DISKWISE identifies candidate morphological features and groups similar observations. It does not independently confirm planets or establish physical discoveries.

**Final goal:** Build a reliable, reproducible and researcher-friendly platform for protoplanetary disk morphology analysis using machine learning.