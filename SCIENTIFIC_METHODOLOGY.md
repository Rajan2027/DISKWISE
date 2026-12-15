# DISKWISE – Scientific Methodology and Known Limitations

## 1. Introduction

This document explains how DISKWISE processes astronomical FITS images, trains its machine learning model, extracts features, performs clustering and analyses disk morphology.

It also explains the limitations of the original ALMA clustering notebook and the scientific validation still required.

**Important:** DISKWISE identifies image patterns and similarities. Its results do not independently confirm planets or physical classifications.

## 2. Scientific Workflow

DISKWISE follows five main processing stages.

### Step 1: FITS Image Loading

The application loads astronomical images from FITS files.

The loading process:

- Searches for the first available image HDU.
- Removes unnecessary singleton dimensions.
- Selects the required image plane.
- Uses plane 0 by default.
- Reads available FITS metadata.

The metadata may include:

- BUNIT (image measurement unit).
- Pixel scale.
- Beam information.
- Rest frequency.

If important metadata is missing, the application generates warnings.

**Limitation:** Plane 0 is selected by default, but it may not contain the correct continuum image. Researchers must verify the correct image plane.

### Step 2: Image Preprocessing

DISKWISE provides two preprocessing methods.

**A. Legacy Preprocessing**

This method follows the original notebook's intended processing steps.

1. Apply ZScale normalization.
2. Clip image values using a contrast setting of 0.25.
3. Resize the image.
4. Subtract the estimated background using Gaussian filtering.
5. Divide the image by its maximum value.

Background subtraction uses:

- Gaussian sigma: image size / 4.
- Background weight: 0.5.

The resizing method uses SciPy and may produce slightly different results from the original PyTorch implementation.

**B. Flux-Preserving Preprocessing**

This method follows a different approach:

1. Divide the image by its peak value.
2. Resize using antialiased downsampling.
3. Avoid ZScale clipping.
4. Avoid background subtraction.

**Important limitation:** Both methods normalize each image independently. Therefore, the original absolute flux information is not preserved.

### Step 3: Convolutional Autoencoder (CAE)

DISKWISE uses a Convolutional Autoencoder to learn important image features.

The model contains:

- Four convolutional blocks in the encoder.
- A fully connected layer.
- A 128-dimensional latent representation by default.
- A mirrored decoder for image reconstruction.

**Training loss function:**

\[
L = 0.85L_{MSE} + 0.15L_{Gradient}
\]

Where:

- MSE measures the difference between the original and reconstructed images.
- Gradient loss measures differences in image intensity gradients.

The gradient loss uses finite differences. It is not SSIM.

**Data augmentation**

During training, the application applies:

- Random rotation between 0° and 360°.
- Horizontal and vertical flips.
- Random noise with standard deviation up to 0.02.
- Brightness changes of approximately ±10%.

These transformations help the model learn image features under different conditions.

### Step 4: Feature Extraction and Clustering

After training, the encoder extracts image features.

The processing sequence is:

1. Extract latent features from the encoder.
2. Apply L2 normalization.
3. Reduce dimensions using PCA.
4. Generate a UMAP projection.
5. Group similar observations using HDBSCAN.

**PCA**
- Uses up to 50 components.
- The actual number depends on the available data.

**UMAP**
- Uses cosine distance.
- Supports 2D and 3D visualization.

**HDBSCAN**
- Uses the EOM cluster selection method.
- Automatically identifies groups of similar observations.
- Identifies unassigned observations as noise (`-1`).

Clustering can be performed in either UMAP space or PCA space.

By default, DISKWISE clusters in UMAP space, following the original notebook's approach.

### Step 5: Morphology Analysis

DISKWISE analyses the structure and intensity distribution of astronomical images.

The analysis includes:

- Azimuthal intensity profiles.
- Image centre selection.
- Optional inclination correction.
- Optional position angle correction.
- Radial distance measurements.
- Ring and gap candidate identification.

When pixel scale information is available, radial distances can be expressed in arcseconds.

**Ring identification:** Looks for local maxima in the radial intensity profile.

**Gap identification:** Looks for local minima between intensity peaks.

These measurements identify possible morphological structures only.

They do not confirm the presence of planets.

## 3. Evaluation Metrics and Their Meaning

DISKWISE uses several metrics to evaluate clustering and model consistency.

| Metric | Purpose | Meaning |
|---|---|---|
| Silhouette Score | Cluster separation | Measures how well observations fit within their assigned clusters. |
| Davies–Bouldin Index | Cluster similarity | Measures similarity between different clusters. Lower values generally indicate better separation. |
| Calinski–Harabasz Index | Cluster separation | Compares between-cluster and within-cluster variation. Higher values generally indicate better separation. |
| ARI | Reference comparison | Measures agreement between predicted groups and reference labels. |
| NMI | Reference comparison | Measures shared information between two groupings. |
| Purity | Reference comparison | Measures how closely clusters correspond to reference categories. |
| Cosine Similarity | Embedding stability | Measures similarity between feature representations. |

### Important Metric Limitations

- Silhouette, Davies–Bouldin and Calinski–Harabasz are calculated using non-noise observations.
- They measure geometric separation, not scientific accuracy.
- UMAP can make clusters appear more separated than they are in the original feature space.
- ARI, NMI and purity require meaningful reference labels.
- Reference labels created from filenames are only useful when the filename information represents genuine scientific categories.

### Robustness Testing

DISKWISE checks whether image embeddings remain similar after applying transformations.

Examples include:

- Rotation.
- Noise.
- Brightness changes.
- Resolution changes.

The application also compares similarity between different images.

This comparison is important because high similarity after transformation is not meaningful if different images are already almost equally similar.

## 4. Problems Identified in the Original Notebook

An audit of the original `ALMA_Disk_Clustering` notebook identified several scientific limitations.

### 4.1 Cluster Interpretation

The notebook reported two clusters containing 34 and 116 images.

The cluster galleries suggest that these groups may primarily separate inclined disks from face-on disks rather than different planet-related structures.

The notebook assigned descriptions such as:

- No planet.
- One planet candidate.

However, these labels were not independently validated and were contradicted by the image galleries.

**DISKWISE approach:** Uses neutral cluster names such as Cluster 0 and Cluster 1.

### 4.2 No Independent Training and Testing

The original notebook trained and evaluated its workflow using all 150 images.

It did not establish an independent test dataset.

Related simulations may also share filename prefixes and underlying simulation characteristics.

**Recommended improvement:** Split data by simulation group rather than randomly splitting individual images.

### 4.3 Rotation Augmentation

The notebook used rotation augmentation but did not test whether the learned features were truly rotation-invariant.

Rotation alone also cannot remove the effects of disk inclination.

### 4.4 Loss of Physical Information

The original preprocessing introduced several limitations:

- ZScale clipping changes intensity information.
- Background subtraction can remove broad structures.
- Image normalization removes absolute flux information.
- Downsampling without antialiasing can introduce image artifacts.

DISKWISE provides an alternative preprocessing method, but absolute flux is still not preserved by independent peak normalization.

### 4.5 FITS Metadata Assumptions

The notebook assumed the selected FITS image plane and units were correct.

However, scientific image interpretation may require:

- Correct image plane.
- Pixel scale.
- Beam size.
- Observing wavelength.
- Physical units.
- Inclination.
- Position angle.

Without these values, some morphology measurements cannot be interpreted physically.

### 4.6 Geometry-Related Limitations

Measurements based on the image centre, circular annuli and normalized image radius do not automatically represent physical disk geometry.

Inclination and position angle must be considered when calculating de-projected radial profiles.

### 4.7 Learning-Rate Warm-up

The original notebook described its training setup as warm-up, but the learning rate remained constant.

DISKWISE uses a different linear warm-up strategy.

### 4.8 PCA Analysis

The original notebook reported:

- 100% explained variance using 50 PCA components.
- Approximately 91% explained variance using the first five components.

This suggests that much of the useful feature variation may be concentrated in a relatively small number of dimensions.

However, it does not establish the optimal latent dimension.

## 5. Validation Status

DISKWISE includes a Validation page for checking clustering quality and model robustness.

### Currently Available

- Clustering evaluation metrics.
- HDBSCAN parameter sensitivity sweeps.
- Rotation robustness checks.
- Noise robustness checks.
- Brightness robustness checks.
- Resolution robustness checks.
- Embedding stability comparisons.

**Important:** HDBSCAN parameter sweeps use a fixed embedding. UMAP parameter sensitivity is not currently included.

### Not Yet Implemented

- A complete independent held-out testing workflow.
- Evaluation on resolution-matched real ALMA observations.

These tasks are required before making stronger scientific conclusions.

## 6. New-Data Inference

DISKWISE allows researchers to upload new FITS files and compare them with previously discovered clusters.

### How It Works

A completed clustering job saves a private artifact containing:

- Fitted PCA transformation.
- Fitted UMAP transformation.
- Fitted HDBSCAN model.

The inference process follows these steps:

1. A researcher uploads new FITS files.
2. The application loads the images.
3. The original preprocessing configuration is applied.
4. The linked trained Autoencoder extracts image features.
5. The saved PCA transformation reduces the features.
6. The saved UMAP transformation projects the features.
7. HDBSCAN approximate prediction assigns observations to existing clusters.

If the original run used PCA space for clustering, prediction uses PCA coordinates.

Otherwise, prediction uses UMAP coordinates.

### Inference API

```http
POST /api/inference/predict
```

### Inference Results

The response includes:

- Assigned cluster.
- Membership strength.
- UMAP coordinates.
- Eight legacy morphology measurements.
- Radial profile results.
- Ring and gap candidates.
- Source and processing warnings.

### Important Inference Limitations

- New observations are assigned to existing clusters.
- New clusters are not discovered automatically.
- Membership strength is not a probability of planet presence.
- Morphology values are normalized processed-image measurements.
- Ring and gap candidates are exploratory results.
- Uploaded temporary FITS files are removed after processing.

**Security:** Only internally generated application artifacts are unpickled. Never load pickle files supplied by untrusted users.

## 7. Account Isolation and Security

DISKWISE uses account-level ownership checks to protect research data.

The following resources are restricted to their owners:

- Datasets.
- Images.
- Jobs.
- Models.
- Feature extraction results.
- Clustering runs.
- Clusters.
- Validation results.
- Reports.

If one researcher attempts to access another researcher's records using an identifier, the application returns a not-found response.

### Additional Production Security Requirements

For a production deployment, the following protections are recommended:

- HTTPS for secure communication.
- Private object storage.
- Regular data backups.
- Rate limiting at the application edge.
- Strong authentication secrets.
- Secure session and cookie configuration.
- A managed background task queue.
- Shared private artifact storage for multiple API instances.

**Note:** Application-level ownership checks provide an important layer of isolation, but they do not replace infrastructure-level security.

## 8. Remaining Scientific Validation Tasks

Before using DISKWISE for strong scientific conclusions, complete the following:

| Priority | Validation Task | Status |
|---|---|---|
| 1 | Run complete application tests | Pending |
| 2 | Verify FITS image plane selection | Required |
| 3 | Verify physical units and metadata | Required |
| 4 | Create independent simulation test data | Pending |
| 5 | Split related simulations by source group | Pending |
| 6 | Compare clustering with known simulation parameters | Pending |
| 7 | Test different image resolutions and noise levels | Partially available |
| 8 | Evaluate using real ALMA observations | Pending |
| 9 | Validate morphology measurements against independent references | Pending |

## 9. Final Conclusion

DISKWISE provides an integrated workflow for astronomical image analysis using machine learning.

It combines:

1. FITS image loading.
2. Image preprocessing.
3. Convolutional Autoencoder training.
4. Feature extraction.
5. PCA and UMAP.
6. HDBSCAN clustering.
7. Morphology analysis.
8. Ring and gap candidate identification.
9. Model validation.
10. New-data inference.
11. Research reporting.
12. Secure account-based data management.

The application extends the original notebook with improved data management, saved model artifacts, validation tools and new-data inference.

However, independent scientific validation is still necessary.

**Final Scientific Statement:** DISKWISE identifies candidate morphological features and similarities between astronomical observations. It does not independently establish planet detections, confirm physical disk classifications or replace expert astronomical interpretation.