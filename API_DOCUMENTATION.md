# DiskWise AI — API Documentation

## 1. Overview

DiskWise AI provides REST APIs for managing astronomical datasets, uploading FITS images, preprocessing, model training, feature extraction, clustering, validation, and new-data inference.

The backend uses **FastAPI**.

### Interactive API documentation

When the backend is running, open:

- **Swagger UI:** `http://localhost:8000/docs`
- **OpenAPI JSON:** `http://localhost:8000/openapi.json`

Swagger UI allows you to inspect API endpoints, view request parameters, test APIs, and examine responses.

---

## 2. API Endpoints

The following table lists the main API endpoints and their purposes.

### 2.1 Analysis and Clustering

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/analysis/{job_id}/report` | Get the analysis report for a job. |
| GET | `/api/clustering` | List clustering runs. |
| POST | `/api/clustering/run` | Start a clustering operation. |
| GET | `/api/clustering/{job_id}/external` | Get external validation scores. |
| GET | `/api/clustering/{job_id}/results` | Get clustering results. |
| GET | `/api/clustering/{job}/radial-profiles?bins=` | Get cluster radial profiles and their standard deviations. |
| GET | `/api/clusters/{cluster_id}` | Get information about a cluster. |
| PATCH | `/api/clusters/{cluster_id}` | Add or update a cluster annotation. |
| GET | `/api/clusters/{cluster_id}/mean-image` | Get the cluster's mean image. |
| GET | `/api/clusters/{cluster_id}/median-image` | Get the cluster's pixel-wise median image. |
| GET | `/api/clusters/{cluster_id}/morphology-summary` | Get statistical morphology summaries and the radial profile. |

**Radial profile parameters:**
- `bins`: Number of radial bins.
- Allowed range: 10–200.
- Default: 50.
- Noise points are excluded.
- Radius is expressed as a fraction of the image half-width.

### 2.2 Dataset Management

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/datasets` | Create a new dataset. |
| GET | `/api/datasets` | List available datasets. |
| GET | `/api/datasets/{dataset_id}` | Get dataset details. |
| DELETE | `/api/datasets/{dataset_id}` | Delete a dataset. |
| GET | `/api/datasets/{dataset_id}/images` | List images in a dataset. |
| POST | `/api/datasets/{dataset_id}/upload` | Upload FITS images to a dataset. |

### 2.3 Image Management and Inspection

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/images/{image_id}` | Get image information. |
| GET | `/api/images/{image_id}/download` | Download an image. |
| GET | `/api/images/{image_id}/morphology` | Get image morphology measurements. |
| GET | `/api/images/{image_id}/preview` | Get an image preview. |
| GET | `/api/images/{id}/header` | Get FITS header information and a celestial WCS summary. |
| GET | `/api/images/{id}/statistics` | Get image statistics. |
| GET | `/api/images/{id}/pixel?x=&y=` | Inspect the value and sky position of a pixel. |
| GET | `/api/images/{id}/quality?saturation=` | Get image quality and noise diagnostics. |

**Image inspection details:**

- **Header:** Returns FITS header cards. Values longer than 500 characters are shortened. Also returns a summary of the World Coordinate System (WCS), when available.
- **Statistics:** Returns minimum, maximum, mean, median, standard deviation, median absolute deviation (MAD), 1st and 99th percentiles, and the fraction of finite pixels.
- **Pixel inspection:** Returns the pixel value, unit, and sky position when available. Coordinates are zero-based, with the origin at the lower-left. Returns `422` if the pixel is outside the image.
- **Quality:** Provides robust noise, background, and masked-pixel diagnostics. The saturation threshold is optional.

### 2.4 Preprocessing

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/preprocessing-runs` | List preprocessing runs. |
| POST | `/api/preprocessing/run` | Start image preprocessing. |
| GET | `/api/preprocessing/{job_id}` | Check preprocessing status. |

### 2.5 Model Training

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/training/start` | Start Autoencoder training. |
| POST | `/api/training/{job_id}/cancel` | Cancel a training job. |
| GET | `/api/training/{job_id}/status` | Check training progress and status. |
| GET | `/api/models` | List available models. |
| GET | `/api/models/{model_id}` | Get model information. |

### 2.6 Feature Extraction

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/features` | List feature extraction jobs. |
| POST | `/api/features/extract` | Start feature extraction. |
| GET | `/api/features/{job_id}` | Get feature extraction results. |
| GET | `/api/features/{job_id}/csv` | Download extracted features as CSV. |

### 2.7 Job Management

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/jobs` | List jobs. |
| GET | `/api/jobs/{job_id}` | Get job details and status. |
| DELETE | `/api/jobs/{job_id}` | Delete a job. |
| POST | `/api/jobs/{job_id}/rerun` | Run a job again. |

### 2.8 Validation

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/validation/checklist` | Get the validation checklist. |
| GET | `/api/validation/results` | List validation results. |
| POST | `/api/validation/run` | Start validation. |
| POST | `/api/validation/external` | Compare clusters against filename-derived reference groups and save the scores. |
| POST | `/api/validation/heldout` | Evaluate a model using a dataset that was not used for its training. |

**External validation:**

The API can derive reference groups from filenames and compare them with clustering results using:

- Adjusted Rand Index (ARI).
- Normalized Mutual Information (NMI).
- Purity.

The reference grouping depends on the filename pattern supplied by the researcher. These scores are meaningful only when that grouping is scientifically appropriate.

The endpoint `GET /api/clustering/{job}/external` calculates the same scores without saving a validation record.

**Held-out validation:**

- Evaluates a model on a separate dataset.
- Compares reconstruction error with training-data reconstruction error.
- Reports images shared with the training dataset.
- Returns `202 Accepted` with a job ID.
- Returns `422` if the evaluation dataset belongs to the model's own training dataset.

This endpoint provides a held-out evaluation capability, but does not by itself establish independent scientific validation or prove planet detection.

### 2.9 Researcher Settings

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/api/settings` | Get the researcher's saved default settings. |
| PUT | `/api/settings` | Save updated default settings. |
| DELETE | `/api/settings` | Reset settings to built-in defaults. |

Settings include:

- Image viewer preferences.
- Preprocessing defaults.
- Model training defaults.
- Clustering defaults.

The API also indicates whether settings have been customized.

**Important settings behavior:**

- Input values are checked against allowed values and ranges.
- Unknown setting keys are rejected.
- Saving replaces the saved settings set.
- Sections omitted from the request use built-in defaults.
- The audit trail records which setting keys changed, but does not store their values.

### 2.10 Authentication and Password Management

| Method | Endpoint | Purpose |
|---|---|---|
| POST | `/api/auth/change-password` | Change the signed-in researcher's password. |

Password-change behavior:

- `403`: The current password is incorrect.
- `422`: The new password is too short or unchanged.
- After a successful change, all other active sessions are signed out.

---

## 3. Authentication API

DiskWise AI uses account-based authentication to protect researcher data.

| Method | Endpoint | Purpose | Access |
|---|---|---|---|
| POST | `/api/auth/register` | Create a researcher account. The response includes `recovery_codes`: 10 one-time codes, shown only here. | Public |
| POST | `/api/auth/login` | Sign in and issue HttpOnly cookies. | Public |
| POST | `/api/auth/refresh` | Renew the access cookie and rotate the refresh session. | Refresh cookie |
| POST | `/api/auth/logout` | Revoke the current refresh session and clear cookies. | Refresh cookie |
| GET | `/api/auth/me` | Get the currently signed-in account. | Authenticated |
| POST | `/api/auth/password-reset` | Set a new password with `email`, `recovery_code` and `new_password`. Uses up the code and signs every session out. Every failure answers the same 400. | Public (rate limited) |
| GET | `/api/auth/recovery-codes` | How many recovery codes are left. | Authenticated |
| POST | `/api/auth/recovery-codes` | Make a new set of 10 codes (the old set stops working). Body: `{"password": ...}`. | Authenticated |
| GET | `/api/auth/admin/users` | List researcher accounts. | Administrator |
| PATCH | `/api/auth/admin/users/{user_id}/status?active=true` | Enable or disable an account. | Administrator |

### Authentication rules

- Registration and login are public.
- Refresh and logout require the refresh cookie.
- The account information endpoint requires authentication.
- Administrator endpoints require administrator permissions.
- Disabling an account also revokes its sessions.

### Data ownership and access control

All dataset, image, job, preprocessing, training, feature extraction, clustering, cluster, validation, and analysis routes require an authenticated account.

Every request is restricted to records owned by the signed-in researcher.

If a user tries to access another researcher's record using its identifier, the application returns `404` instead of revealing that the record belongs to another account.

The `/api/health` endpoint remains public for container health checks.

---

## 4. New-Data Inference API

### Endpoint

`POST /api/inference/predict?clustering_job_id={id}`

This endpoint assigns new FITS images to an existing clustering model.

### Supported file formats

- `.fits`
- `.fit`
- `.fts`

The request uses multipart form data with one or more `files` fields.

### How inference works

The selected clustering job must:

1. Be completed successfully.
2. Have been created after fitted-transform artifact persistence was introduced.
3. Have the required model and clustering artifacts available.

The inference process:

1. Receives the uploaded FITS images.
2. Applies the preprocessing configuration recorded in the selected clustering run.
3. Loads the linked Autoencoder checkpoint.
4. Extracts image embeddings.
5. Applies the fitted PCA transformation.
6. Applies the fitted UMAP transformation.
7. Uses HDBSCAN `approximate_predict` to assign the image to an existing cluster or classify it as noise.

If the original clustering run used PCA space, prediction uses PCA coordinates. Otherwise, it uses UMAP coordinates.

### Response information

The response contains:

- Existing cluster assignment or noise status.
- HDBSCAN membership strength.
- UMAP coordinates.
- Processed-image morphology features.
- Radial-profile ring and gap candidates.
- Relevant processing warnings.

### Important limitations

- Inference assigns images to existing clusters; it does not discover new clusters.
- Membership strength is not a calibrated probability of planet presence.
- Morphology measurements are based on processed images.
- Ring and gap outputs are exploratory candidates, not confirmed physical structures or planet detections.

### Security

- Uploaded temporary FITS files are removed after inference.
- The application only loads private artifacts generated by its own clustering worker.
- User-provided pickle files must never be uploaded or loaded.

---

## 5. Cluster Morphology Summary API

### 5.1 Morphology Summary

**Endpoint:**

`GET /api/clusters/{cluster_id}/morphology-summary`

Returns statistical summaries of the cluster's morphology.

The response includes:

- Mean values.
- Standard deviation.
- Median values.
- Eight notebook-style morphology features.
- Cluster mean radial profile.
- Standard-deviation envelope around the radial profile.

Measurements are reported in normalized processed-pixel units.

They should not be interpreted as calibrated physical flux measurements.

### 5.2 Cluster Median Image

**Endpoint:**

`GET /api/clusters/{cluster_id}/median-image`

Returns the pixel-wise median image of the cluster's preprocessed members.

### 5.3 Cluster Mean Image

**Endpoint:**

`GET /api/clusters/{cluster_id}/mean-image`

Returns the pixel-wise mean image of the cluster's preprocessed members.

These endpoints help researchers compare the typical morphology of images assigned to a cluster.

---

## 6. API Response Conventions

### 6.1 Long-running operations

Some operations take longer because they process images or train machine-learning models.

These operations return:

`202 Accepted`

The response provides a job identifier. The frontend should use that identifier to monitor progress.

Long-running operations include:

- Preprocessing.
- Model training.
- Feature extraction.
- Clustering.
- Validation.

### 6.2 Job status values

| Status | Meaning |
|---|---|
| `queued` | The job is waiting to start. |
| `running` | The job is currently executing. |
| `completed` | The job finished successfully. |
| `failed` | The job failed. |
| `cancelling` | A cancellation request is being processed. |
| `cancelled` | The job was cancelled. |

Use the following endpoint to check job progress:

`GET /api/jobs/{job_id}`

### 6.3 Pagination

List endpoints support:

- `limit`: Maximum number of records to return.
- `offset`: Number of records to skip.

The response follows this structure:

```json
{
  "items": [],
  "total": 0,
  "limit": 20,
  "offset": 0
}
```

### 6.4 Error responses

Errors use this general format:

```json
{
  "detail": "Description of the error"
}
```

Common HTTP status codes:

| Status code | Meaning |
|---|---|
| `403` | Forbidden or incorrect current password. |
| `404` | Requested resource was not found or is not accessible. |
| `409` | Conflict or invalid resource state. |
| `413` | Too many uploaded files. |
| `422` | Invalid input or validation error. |

The exact error response depends on the endpoint.

### 6.5 FITS upload results

Each uploaded file receives an individual result.

| Result | Meaning |
|---|---|
| `stored` | The file was accepted and stored. |
| `duplicate` | A file with the same content hash already exists. |
| `rejected` | The file was not accepted. The response includes a reason. |

---

## 7. Security Requirements

DiskWise AI handles researcher accounts, astronomical datasets, uploaded FITS files, and machine-learning artifacts.

The following practices are important when deploying the application.

1. Keep the API behind HTTPS in production.
2. Do not expose development deployments to untrusted networks.
3. Require authentication for all private data and analysis routes.
4. Enforce account ownership checks on every resource lookup.
5. Store uploaded files and generated artifacts in private storage.
6. Never load user-provided pickle files.
7. Use secure authentication cookies.
8. Protect the authentication secret key.
9. Configure CORS with trusted frontend origins.
10. Back up the database and private storage.
11. Use appropriate access controls for administrator endpoints.

---

## 8. Typical Research Workflow

The API supports the following general research workflow:

1. **Register or log in:** Create a researcher account or sign in.
2. **Create a dataset:** Create a dataset for astronomical observations.
3. **Upload FITS files:** Add supported FITS images.
4. **Inspect images:** Review image previews, FITS headers, statistics, pixels, and quality diagnostics.
5. **Preprocess images:** Apply the selected preprocessing configuration.
6. **Train the Autoencoder:** Learn image representations.
7. **Extract features:** Generate latent image features.
8. **Run clustering:** Apply PCA, UMAP, and HDBSCAN.
9. **Explore clusters:** Inspect cluster assignments, representative images, and morphology summaries.
10. **Validate results:** Run available validation procedures and inspect their limitations.
11. **Generate reports:** Retrieve analysis reports.
12. **Run inference:** Assign new FITS images to an existing clustering run.

---

## 9. Scientific Interpretation

The API provides tools for image processing, representation learning, clustering, and morphology analysis.

However, API results must be interpreted carefully.

- A cluster represents a group of images that are similar in the selected feature space.
- A cluster label is not a verified physical classification.
- A ring or gap candidate is not proof of a planet.
- HDBSCAN membership strength is not a probability of planet presence.
- Silhouette and other clustering metrics measure geometric separation, not scientific accuracy.
- Normalized processed-image measurements are not equivalent to calibrated physical measurements.

Any claim about planet formation or planet detection requires independent scientific evidence.

---

## 10. Important Development Note

The endpoint list in this document is based on the provided API inventory.

The running backend's `/openapi.json` is the authoritative source for the currently registered API routes, request schemas, response schemas, and parameter definitions.

Use `/docs` to test the actual implementation and verify endpoint behavior before deployment.