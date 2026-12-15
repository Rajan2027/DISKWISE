# DISKWISE — Build Notes and Integration Report

## 1. Overview

This document describes the latest DISKWISE integration updates, including machine-learning inference, cluster analysis, dashboard improvements, security, accessibility, documentation, and build verification.

The main goal of this revision is to connect the scientific analysis pipeline with the application and provide researchers with a more complete workflow for analyzing ALMA protoplanetary disk images.

---

## 2. Implemented Features

### 2.1 Saved Clustering Models and Transformations

The application now saves the fitted transformations after every newly completed clustering run.

Saved components include:

- PCA transformation.
- UMAP transformation.
- HDBSCAN clustering model.

These saved components allow new images to be processed using the same feature space and clustering configuration as the original run.

### 2.2 New-Data Inference API

Added an authenticated inference endpoint:

`POST /api/inference/predict`

The API accepts multiple FITS files and uses the selected clustering run.

The inference process:

1. Loads the selected clustering run.
2. Applies its recorded preprocessing settings.
3. Loads the linked Autoencoder checkpoint.
4. Extracts image embeddings.
5. Applies the saved PCA transformation.
6. Applies the saved UMAP transformation when applicable.
7. Uses HDBSCAN `approximate_predict` to assign images to existing clusters.

The response provides cluster assignments, membership strengths, and morphology information.

### 2.3 New-Data Inference Workspace

Added a dedicated New-data inference page.

Researchers can:

- Upload multiple FITS files.
- Select a completed clustering run.
- View predicted cluster assignments.
- Inspect HDBSCAN membership strengths.
- Review morphology summaries.

This provides a user interface for testing new observations against existing clustering results.

### 2.4 Cluster Morphology Summaries

Added cluster-level statistical summaries for the eight notebook-style morphology features.

The summaries include:

- Mean.
- Standard deviation.
- Median.
- Mean radial profile.

These measurements help researchers compare the morphology of different clusters.

### 2.5 Cluster Median Image

Added a new API endpoint that returns the pixel-wise median image of a cluster.

The Cluster Explorer now displays:

- Mean image preview.
- Median image preview.

This allows researchers to examine representative cluster morphology using two different statistical summaries.

### 2.6 Dashboard Improvements

Expanded the dashboard with additional research information:

- Latest UMAP cluster map.
- Cluster-size summary.
- Model training-loss visualization.

These additions make it easier to monitor clustering results and model training progress.

### 2.7 Account-Level Data Protection

Added owner-scoped access control for:

- Datasets.
- Images.
- Jobs.
- Preprocessing runs.
- Models.
- Features.
- Clusters.
- Validation results.
- Reports.

Researchers can access only records belonging to their own accounts.

### 2.8 Documentation and Traceability

Updated the project documentation with:

- Notebook-to-application traceability.
- API documentation.
- Scientific methodology documentation.
- Installation instructions.
- Operational limitations.

Frontend dashboard test mocks were also updated to support the additional API calls.

---

## 3. Build Verification Results

The following checks were attempted in the build environment.

| Verification | Result | Explanation |
|---|---|---|
| Python source compilation | <escape>Passed</escape> | Backend and scientific modules compiled successfully. |
| Backend test collection | Blocked | `astropy` was missing and could not be installed because network/DNS access was unavailable. |
| Frontend dependency installation | Incomplete | The offline cache did not contain all required packages, including `yallist`. |
| TypeScript checks | Not completed | Frontend dependencies were unavailable. |
| Vitest tests | Not completed | Frontend dependencies were unavailable. |
| Vite production build | Not completed | Frontend dependencies were unavailable. |

### Python compilation command

```powershell
python -m compileall -q backend diskwise_core
```

<badge color="success">Passed</badge>

### Backend test command

```powershell
pytest -q
```

<badge color="warning">Blocked by missing dependency</badge>

The test suite could not be collected because `astropy` was unavailable in the environment.

### Frontend build commands

```powershell
npm ci
npm run build
```

<badge color="warning">Not verified</badge>

Dependency installation was incomplete because the offline package cache did not contain every required package.

**Important:** No claim is made that the complete backend or frontend test suites passed in this revision.

---

## 4. Important Operational Requirements

### 4.1 Existing Clustering Runs

Clustering runs created before this revision do not contain persisted PCA, UMAP, and HDBSCAN transformation artifacts.

Therefore, new-data inference is not available for those older runs.

**Required action:** Re-run clustering to generate the required artifacts.

### 4.2 Inference Limitations

The inference system uses HDBSCAN `approximate_predict`.

This means:

- New images can be assigned to existing clusters.
- Images can also be classified as noise.
- The system cannot discover new clusters during inference.

A new clustering run is required to discover potentially new groups.

### 4.3 Private Model Artifacts

The application stores generated model and clustering artifacts in a private models directory.

Important security rules:

- Artifacts must be generated by the server.
- Do not accept user-uploaded pickle files.
- Do not load untrusted serialized model artifacts.

### 4.4 Background Job Architecture

The application currently uses in-process background jobs.

This is suitable for the current deployment architecture, but it has limitations when running multiple backend instances.

Before horizontal or multi-instance deployment, implement:

- A durable background job queue.
- Shared private artifact storage.
- Reliable job-state coordination.
- Appropriate worker management.

---

## 5. Scientific Limitations

DISKWISE provides image morphology analysis, feature extraction, clustering, and exploratory inference.

Its outputs must be interpreted carefully.

- Cluster assignments represent similarity in the selected feature space.
- HDBSCAN membership strength is not a probability of planet presence.
- Ring and gap measurements are exploratory morphology candidates.
- A cluster does not represent a verified physical classification.
- New-data inference does not independently establish the presence of planets.

**Research integrity:** DISKWISE identifies candidate morphological features and image similarities. It does not directly detect or confirm planets.

---

# 6. Product-Wide Quality Improvements

<text color="secondary" weight="medium" size="xs">November 2026 revision</text>

The application also received improvements to accessibility, responsive design, usability, and documentation.

### 6.1 Accessibility Improvements

Added:

- Keyboard-accessible skip-to-content link.
- Semantic main content landmark.
- Escape-key support for closing the mobile navigation drawer.
- Consistent visible keyboard focus indicators.

These improvements make the application easier to navigate using a keyboard and assistive technologies.

### 6.2 Responsive Design and Motion

Added:

- Improved small-screen layout containment.
- Reduced-motion support.

These changes improve usability on smaller devices and for users who prefer reduced animations.

They do not change API contracts or the scientific analysis workflow.

### 6.3 Inference Page Improvements

Improved inference feedback:

- Null and non-finite morphology values display as an em dash (`—`) instead of `undefined`.
- Errors are announced to assistive technology.
- Active processing status is announced.
- Results tables now include accessible captions.

### 6.4 Product Metadata

Updated:

- Browser page title.
- Page description metadata.
- DISKWISE product identity.

### 6.5 Installation and Project Documentation

Added or updated:

- Root `README.md`.
- Backend `requirements.txt`.
- Windows PowerShell setup instructions.
- Application launch commands.
- Test commands.
- Scientific limitations.
- Operational requirements.

Also corrected outdated API documentation that conflicted with the implemented authentication and owner-scoped access controls.

---

## 7. Remaining Verification Tasks

The following checks should be completed in a suitable development environment.

### Backend

- [ ] Install all dependencies from `requirements.txt`.
- [ ] Confirm `astropy` is installed.
- [ ] Run the complete backend test suite.
- [ ] Test FITS upload and preprocessing.
- [ ] Test Autoencoder training.
- [ ] Verify checkpoint saving and loading.
- [ ] Test PCA and UMAP transformation persistence.
- [ ] Test HDBSCAN inference.
- [ ] Test account-level data isolation.

### Frontend

- [ ] Install dependencies using `npm ci`.
- [ ] Run TypeScript checks.
- [ ] Run all Vitest tests.
- [ ] Run the Vite production build.
- [ ] Test dashboard visualizations.
- [ ] Test the New-data inference workspace.
- [ ] Test keyboard navigation and responsive layouts.

### Deployment

- [ ] Test Docker deployment.
- [ ] Test PostgreSQL integration.
- [ ] Verify private artifact storage.
- [ ] Test background job reliability.
- [ ] Verify HTTPS and authentication cookie configuration.
- [ ] Test the application in a real browser.

---

## 8. Final Build Assessment

### Implemented in this revision

- Saved PCA, UMAP, and HDBSCAN transformations.
- Authenticated multi-file FITS inference.
- New-data inference workspace.
- Cluster morphology summaries.
- Cluster median-image endpoint.
- Mean and median cluster previews.
- Expanded dashboard visualizations.
- Owner-scoped data access.
- Updated scientific and API documentation.
- Improved accessibility.
- Improved responsive design.
- Updated installation and testing instructions.

### Verification status

<badge color="success">Python compilation passed</badge> <badge color="warning">Full test suites not verified</badge>

The Python source compilation succeeded. Backend test collection was blocked by missing `astropy`, and frontend build verification was blocked by incomplete dependency installation.

### Final conclusion

This revision expands DISKWISE from a clustering and morphology analysis application into a more integrated research workflow with saved clustering transformations, new-data inference, cluster summaries, and improved dashboard functionality.

However, the complete scientific pipeline and frontend production build still require verification in an environment with all dependencies installed.

**Priority:** Complete PyTorch-based inference and training tests, run the full backend and frontend test suites, and then perform browser and deployment testing before treating this revision as production-ready.