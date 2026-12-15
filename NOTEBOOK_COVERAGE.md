# Notebook Coverage – ALMA Disk Clustering

This document explains how the DiskWise AI application compares with the original `ALMA_Disk_Clustering` notebook, which contains 17 sections.

The comparison was made by reading the source code. The application was not tested using the notebook's original dataset.

**Important:** The original notebook reports 2 clusters and a silhouette score of 0.8463 using 150 files. DiskWise AI has not yet been verified to produce the same results.

## 1. Status Meaning

- **Done:** The feature is implemented in the application.
- **Different on Purpose:** The application intentionally uses a different approach.
- **Planned:** The feature has not been implemented yet.

## 2. Features Already Available

The following notebook features are already implemented in DiskWise AI.

### Data Loading and Preprocessing

- FITS file loading and image HDU searching.
- Automatic removal of unnecessary dimensions.
- Image plane selection (plane 0 by default).
- ZScale normalization.
- Percentile normalization.
- Min-max normalization.
- Background subtraction.
- Image resizing.
- Image augmentation:
  - Rotation (0–360 degrees).
  - Horizontal and vertical flips.
  - Noise addition (up to 0.02).
  - Brightness adjustment (±10%).

### Deep Learning Model

- Autoencoder architecture with a 128-dimensional latent space.
- Combined loss function:
  - 85% Mean Squared Error (MSE).
  - 15% Gradient loss.
- AdamW optimizer.
- Learning-rate settings: 3e-4 / 1e-4.
- Gradient clipping (1.0).
- Best model checkpoint saving.
- L2 feature normalization.

### Dimensionality Reduction and Clustering

- PCA.
- UMAP visualization in 2D and 3D.
- Cosine distance.
- UMAP minimum distance: 0.05.
- Automatic neighbour selection.
- HDBSCAN clustering.
- Excessively noisy points are identified as noise.

### Scientific Analysis

- Silhouette score.
- Davies–Bouldin index.
- Calinski–Harabasz index.
- Cluster visualization in 2D and 3D.
- Mean cluster images.
- Median cluster images.
- Medoid cluster images.
- Individual image radial profiles.
- Ring and gap candidate identification.
- Cluster-level morphology measurements.
- Mean and standard deviation calculations.

### Reports and Inference

- CSV reports.
- JSON reports.
- HTML reports.
- PDF reports.
- PNG exports.
- Saved clustering states.
- New-data inference using saved clustering results.

## 3. Additional Features Beyond the Notebook

DiskWise AI also includes features that extend the original notebook:

1. Training and validation split by simulation.
2. Held-out evaluation.
3. Robustness testing.
4. Clustering stability checks.
5. Parameter sensitivity sweeps.
6. Reference comparisons.
7. User accounts and authentication.
8. Job history.
9. Application settings.

## 4. Features That Work Differently

Some features intentionally behave differently from the original notebook.

### 4.1 Cluster Descriptions

**Notebook:** Uses predefined labels such as "Single gap – 1 planet candidate".

**DiskWise AI:** Allows researchers to add their own cluster annotations.

**Reason:** The clustering pipeline alone cannot confirm that a particular morphology represents a planet. Scientific interpretation should be performed by the researcher.

### 4.2 Learning-Rate Warm-up

**Notebook:** Keeps the learning rate constant for the first five epochs.

**DiskWise AI:** Uses a linear learning-rate warm-up.

**Reason:** The application uses a different training strategy.

### 4.3 UMAP Epochs

**Notebook:** Uses 500 epochs.

**DiskWise AI:** Uses UMAP's default epoch configuration.

**Reason:** The application relies on UMAP's default optimization settings.

## 5. Planned Features

The following features are planned for future development. They will be implemented in the order shown below.

| Priority | Feature | Notebook Section | Status |
|---|---|---|---|
| 1 | Mean radial profile per cluster with spread | Section 12 | Done |
| 2 | UMAP coloured by a measurement | Section 11 | Planned |
| 3 | Display new inference points on the training UMAP | Section 16 | Planned |
| 4 | Input, reconstruction and residual images | Section 5 | Planned |
| 5 | PCA variance-explained plot | Section 7 | Planned |
| 6 | HDBSCAN condensed tree visualization | Section 9 | Planned |
| 7 | Display membership probability through UMAP point size | Section 9 | Planned |
| 8 | Dataset pixel statistics histograms and random-sample grid | Section 1.3 | Planned |
| 9 | Per-cluster measurement histograms | Section 11 | Planned |
| 10 | Learning-rate curve beside the loss curve | Section 4 | Planned |
| 11 | Download model checkpoint and clustering state | Section 15 | Planned |
| 12 | Display total flux and peak flux in cluster summaries | Section 11 | Planned |

### Details of Completed Feature #1

The mean radial profile per cluster is already available.

- Location: Cluster Explorer.
- Feature: Mean radial profile per cluster.
- API endpoint:

```http
GET /api/clustering/{job}/radial-profiles
```

### Details of Feature #12

Total flux and peak flux are already calculated by the application. However, they are not yet displayed in the cluster summary.

## 6. Features Not Planned

### Google Drive Import

**Notebook Section:** 1.1

Google Drive import is not planned.

**Reason:** It requires Google authentication and sign-in integration, which does not fit the current offline desktop application direction.

Users can upload their FITS files directly instead.

## 7. Development Priority

The recommended implementation order is:

1. Complete the measurement-coloured UMAP.
2. Add inference points to the training UMAP.
3. Add input, reconstruction and residual image visualization.
4. Add the PCA variance-explained chart.
5. Add the HDBSCAN condensed tree.
6. Display membership probabilities.
7. Add dataset-level statistics.
8. Add per-cluster measurement histograms.
9. Display the learning-rate curve.
10. Add model and clustering-state downloads.
11. Display total flux and peak flux in cluster summaries.

## 8. Scientific Limitations

Keep the following points in mind:

- Matching the notebook's code does not guarantee identical clustering results.
- Different preprocessing, random seeds, training settings and library versions can change the results.
- A high silhouette score does not prove the existence of planets.
- HDBSCAN clusters represent groups of similar features, not confirmed astronomical objects.
- Ring and gap measurements should be treated as candidate morphological features, not confirmed planet detections.
- Scientific conclusions require independent validation against appropriate observations and references.

## 9. Final Summary

DiskWise AI already implements most of the important data-processing, deep-learning, dimensionality-reduction, clustering, morphology-analysis and reporting functionality from the original ALMA clustering notebook.

It also extends the original workflow with validation, robustness testing, stability analysis, saved clustering states and new-data inference.

The remaining work focuses mainly on improving scientific visualizations, cluster-level statistics and model export functionality.

**Overall goal:** Develop DiskWise AI into a reliable, researcher-friendly platform for protoplanetary disk morphology analysis while maintaining scientific transparency and reproducibility.