# Installation (local)

Requirements: Python 3.10+ (developed on 3.12), Node 18+ (developed on 22), ~3 GB free disk (PyTorch is large).

## 1. Backend
```bash
python -m venv .venv && source .venv/bin/activate      # Windows: .venv\Scripts\activate
pip install -r requirements.txt
pip install torch torchvision                           # CPU build is fine; GPU optional
pytest                                                  # 70+ tests; torch tests run if torch is installed
uvicorn backend.app.main:create_app --factory --reload  # API on :8000, docs at /docs
```
For a production deployment, set a stable `DISKWISE_AUTH_SECRET_KEY` (at least 32 random characters), enable secure cookies behind HTTPS, and use PostgreSQL. Environment variables: `DISKWISE_DATABASE_URL` (default `sqlite:///./diskwise.db`), `DISKWISE_STORAGE_DIR`
(default `./storage`), `DISKWISE_MAX_UPLOAD_MB` (200), `DISKWISE_MAX_FILES` (200), `DISKWISE_CORS_ORIGINS`,
`DISKWISE_AUTO_CREATE_TABLES` (true in dev; set false and use Alembic in production).

## 2. Frontend
```bash
cd frontend && npm install && npm run dev               # http://localhost:5173, proxies /api to :8000
```

## 3. First run through the UI
1. **Datasets** → create a dataset (mark it *synthetic* or *observed*) → upload FITS files.
2. Dataset page → **Run preprocessing**.
3. **Models & pipeline** → train → extract features → cluster.
4. **Cluster explorer** to inspect UMAP groups, member galleries, mean/median images and morphology summaries.
5. **Validation** to run rotation/noise/brightness/resolution checks and HDBSCAN sensitivity sweeps.
6. **Reports** to export PDF/HTML/JSON/CSV/PNG.
7. **New-data inference** to upload FITS files and assign them against a newly created saved clustering run.

## Before you trust results
- Check which FITS plane holds the continuum image. The loader defaults to plane 0 (`layer` parameter); this was assumed by the original notebook and is **not verified**.
- Inclination and position angle are never read from headers; enter them yourself for de-projected radial profiles.
- Training on a GPU is not required. Measured in development: one epoch of 150 images at 128 px took ~4 s on one CPU thread, so the notebook's 80 epochs take roughly 5–6 minutes (single measurement on a small sandbox; yours will differ).
# DiskWise AI – Installation Guide

Follow these simple steps to install and run DiskWise AI on your Windows computer.

## 1. Requirements

Before starting, make sure you have:

- **Python:** 3.10 or newer (Python 3.12 recommended).
- **Node.js:** 18 or newer (Node.js 22 recommended).
- **Free storage:** At least 3 GB.
- **Internet connection:** Required to download packages.

## 2. Backend Installation (Python)

### Step 1: Open PowerShell

Go to your DiskWise AI project folder:

```powershell
cd "D:\RAJAN KUMAR\WEBSITE\diskwise"
```

### Step 2: Create a Virtual Environment

```powershell
python -m venv .venv
```

### Step 3: Activate the Virtual Environment

```powershell
.venv\Scripts\Activate.ps1
```

### Step 4: Install Required Packages

```powershell
pip install -r requirements.txt
```

### Step 5: Install PyTorch

```powershell
pip install torch torchvision
```

PyTorch is required for machine learning. CPU installation is sufficient; a GPU is optional.

### Step 6: Run Tests

```powershell
pytest
```

This checks whether the backend is working correctly.

### Step 7: Start the Backend Server

```powershell
uvicorn backend.app.main:create_app --factory --reload
```

The backend will be available at:

- **API:** http://127.0.0.1:8000
- **API Documentation:** http://127.0.0.1:8000/docs

Keep this PowerShell window open while using the application.

## 3. Frontend Installation (React)

Open a second PowerShell window.

### Step 1: Open the Frontend Folder

```powershell
cd "D:\RAJAN KUMAR\WEBSITE\diskwise\frontend"
```

### Step 2: Install Dependencies

```powershell
npm install
```

### Step 3: Start the Frontend

```powershell
npm run dev
```

Open your browser and visit:

**http://localhost:5173**

Your DiskWise AI application should now be running.

## 4. How to Use DiskWise AI

Follow these steps inside the application:

1. **Create a Dataset**
   - Open the Datasets section.
   - Create a new dataset.
   - Select Synthetic or Observed.
   - Upload your FITS files.

2. **Preprocess Images**
   - Open your dataset.
   - Click Run Preprocessing.

3. **Train the Model**
   - Open Models & Pipeline.
   - Start model training.

4. **Extract Features and Cluster**
   - Extract features from your images.
   - Run clustering to group similar disk images.

5. **Explore Clusters**
   - Open Cluster Explorer.
   - View UMAP groups, image galleries, and morphology summaries.

6. **Validate Results**
   - Run rotation, noise, brightness, and resolution tests.
   - Check HDBSCAN sensitivity.

7. **Generate Reports**
   - Export reports in PDF, HTML, JSON, CSV, or PNG formats.

8. **Test New Data**
   - Upload new FITS files.
   - Assign them to an existing saved clustering run.

## 5. Important Things to Remember

Before trusting your results, check the following:

- **FITS Image Selection:** The software selects image plane 0 by default. Make sure it contains the correct continuum image.
- **Inclination and Position Angle:** Enter these values manually when calculating de-projected radial profiles.
- **GPU:** A GPU is not required. You can train the model using your CPU.

### Training Performance

In development testing:

- 150 images were processed at 128 × 128 resolution.
- One training epoch took approximately 4 seconds using one CPU thread.
- 80 epochs took approximately 5–6 minutes.

Actual performance depends on your computer and configuration.

## 6. Production Deployment (Optional)

If you want to make DiskWise AI available to other users, configure the following:

- Use PostgreSQL instead of SQLite.
- Set a strong `DISKWISE_AUTH_SECRET_KEY` with at least 32 random characters.
- Enable secure cookies when using HTTPS.
- Configure database and storage settings.
- Configure allowed CORS origins.
- Disable automatic table creation.
- Use Alembic database migrations.

### Environment Variables

| Variable | Purpose | Default |
|---|---|---|
| `DISKWISE_DATABASE_URL` | Database connection | SQLite |
| `DISKWISE_STORAGE_DIR` | File storage location | `./storage` |
| `DISKWISE_MAX_UPLOAD_MB` | Maximum upload size | 200 MB |
| `DISKWISE_MAX_FILES` | Maximum number of files | 200 |
| `DISKWISE_CORS_ORIGINS` | Allowed frontend origins | Project configuration |
| `DISKWISE_AUTO_CREATE_TABLES` | Automatic database table creation | `true` in development |
| `DISKWISE_AUTH_SECRET_KEY` | Authentication security key | Must be configured for production |

## 7. How to Stop the Application

To stop the backend and frontend servers:

1. Open the respective PowerShell windows.
2. Press `Ctrl + C`.
3. Both servers will stop.

## 8. Recommended Installation Order

For the first installation, follow this order:

1. Install Python and Node.js.
2. Set up the backend.
3. Install PyTorch.
4. Run backend tests.
5. Start the backend server.
6. Set up the frontend.
7. Start the frontend server.
8. Open DiskWise AI in your browser.

**Recommendation:** Start with local installation. Verify that the backend, frontend, authentication, model training, and report generation work correctly before deploying the application to production.