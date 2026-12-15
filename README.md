# DISKWISE

**An AI-powered research workspace for protoplanetary disk morphology analysis.**

DISKWISE is a full-stack application designed to analyse astronomical FITS images using image processing, deep learning, feature extraction, dimensionality reduction and clustering.

It provides a complete workflow for uploading astronomical images, preprocessing data, training machine learning models, exploring clusters, validating results and analysing new observations.

> **Scientific Scope:** DISKWISE identifies image morphology patterns and similarities in model space. Candidate rings, gaps and cluster labels are not confirmed planet detections or physical classifications.

---

## 1. Project Features

- **FITS Image Processing:** Upload and process astronomical FITS files.
- **Image Preprocessing:** Normalize images, remove background noise and resize images.
- **Deep Learning:** Train a Convolutional Autoencoder (CAE).
- **Feature Extraction:** Generate 128-dimensional image representations.
- **Dimensionality Reduction:** Use PCA and UMAP for feature visualization.
- **Clustering:** Group similar images using HDBSCAN.
- **Morphology Analysis:** Measure image structures, radial profiles, rings and gaps.
- **Cluster Explorer:** Explore cluster members, average images and statistical summaries.
- **Validation:** Perform robustness, stability and parameter sensitivity tests.
- **New-Data Inference:** Analyse new FITS files using previously trained clustering models.
- **Reports:** Export results in PDF, HTML, JSON, CSV and PNG formats.

## 2. Project Structure

```text
DISKWISE/
│
├── frontend/                 # React frontend application
│   ├── React 18
│   ├── TypeScript
│   ├── Vite
│   ├── Vitest
│   └── Plotly
│
├── backend/
│   └── app/                  # FastAPI backend
│       ├── API
│       ├── Authentication
│       ├── Database
│       ├── Private Storage
│       └── Background Jobs
│
├── diskwise_core/            # Scientific processing engine
│   ├── FITS Loading
│   ├── Preprocessing
│   ├── Morphology Analysis
│   ├── Model Training
│   ├── Feature Extraction
│   ├── Clustering
│   └── Inference
│
├── migrations/               # Alembic database migrations
│
├── tests/                    # Scientific, regression and safety tests
│
├── desktop/                  # Desktop application setup
│
├── requirements.txt
├── ARCHITECTURE.md
├── API_DOCUMENTATION.md
├── BUILD_NOTES.md
├── AUDIT_FIXES.md
└── README.md
```

## 3. Desktop Application

DISKWISE can also run as a desktop application.

The desktop version provides:

- A normal desktop window.
- No need to manually open backend and frontend terminals.
- Local application data stored in your user folder.
- Reduced risk of port conflicts through managed startup.

For installation instructions, see:

`desktop/README.md`

### Windows Desktop Setup

Open PowerShell in the project root and run:

```powershell
powershell -ExecutionPolicy Bypass -File desktop\setup_desktop.ps1
```

The setup script configures the application and creates a desktop shortcut.

## 4. Windows Installation (Local Development)

### Requirements

- Python 3.11 recommended.
- Node.js 18 or newer.
- npm.
- At least 3 GB of free disk space, with additional space recommended for datasets and model artifacts.

### Step 1: Open the Project Folder

```powershell
cd "D:\RAJAN KUMAR\WEBSITE\diskwise"
```

### Step 2: Create a Virtual Environment

```powershell
py -3.11 -m venv .venv
```

### Step 3: Activate the Environment

```powershell
.\.venv\Scripts\Activate.ps1
```

### Step 4: Upgrade pip

```powershell
python -m pip install --upgrade pip
```

### Step 5: Install Dependencies

```powershell
pip install -r requirements.txt
```

## 5. Configure Environment Variables

Generate a secure application secret:

```powershell
$env:DISKWISE_AUTH_SECRET_KEY = python -c "import secrets; print(secrets.token_urlsafe(48))"
```

Configure the development environment:

```powershell
$env:DISKWISE_AUTO_CREATE_TABLES = "true"

$env:DISKWISE_STORAGE_DIR = (Join-Path (Get-Location) "storage")
```

These settings configure authentication, database initialization and file storage.

## 6. Start the Backend

**Important:** Always start the backend from the main project folder, not from `backend\app`.

Run:

```powershell
python -m uvicorn backend.app.main:create_app --factory --reload
```

Backend addresses:

- API: http://localhost:8000
- Interactive API documentation: http://localhost:8000/docs

Keep this terminal open.

## 7. Start the Frontend

Open a second PowerShell window.

Go to the frontend directory:

```powershell
cd "D:\RAJAN KUMAR\WEBSITE\diskwise\frontend"
```

Install frontend dependencies:

```powershell
npm ci
```

Start the development server:

```powershell
npm run dev
```

Open the Vite URL displayed in the terminal.

Normally:

http://localhost:5173

The Vite development server automatically forwards `/api` requests to:

`http://127.0.0.1:8000`

### If Port 8000 Is Already in Use

If another application is using port 8000, configure the frontend to connect to another backend port.

For example:

```powershell
$env:DISKWISE_API_URL = "http://127.0.0.1:8001"

npm run dev
```

Make sure the backend is actually running on port 8001.

## 8. Application Settings

DISKWISE provides four settings sections.

### Appearance

- System theme.
- Dark theme.
- Light theme.

Your appearance preference is remembered in the browser.

### Defaults

Stores individual researcher preferences on the server.

These settings automatically fill commonly used forms:

- Image viewer.
- Preprocessing.
- Model training.
- Clustering.

Settings are stored in the `user_settings` database table.

### Password

Allows users to change their account password.

Changing the password also signs out other active sessions.

### Sessions & Activity

Displays account sign-ins and security-related events.

### Database Migration

The `user_settings` table is introduced through migration `0003_user_settings`.

For development, automatic table creation can handle this when enabled.

For production, run:

```powershell
alembic upgrade head
```

## 9. Production and Database Configuration

Before deploying DISKWISE for multiple users, configure the following security settings.

### Authentication Security

Set a unique application secret containing at least 32 characters.

```powershell
$env:DISKWISE_AUTH_SECRET_KEY = "YOUR_STRONG_SECRET_KEY"
```

### Secure Cookies

When using HTTPS:

```powershell
$env:DISKWISE_COOKIE_SECURE = "true"
```

### CORS Configuration

Set the exact frontend URLs allowed to communicate with the backend.

Do not use wildcard origins with credentialed cookies.

### PostgreSQL Database

For production, PostgreSQL is recommended instead of SQLite.

Configure the database URL:

```powershell
$env:DISKWISE_DATABASE_URL = "YOUR_POSTGRESQL_CONNECTION_URL"
```

Install the PostgreSQL driver:

```powershell
pip install "psycopg[binary]"
```

Run database migrations:

```powershell
alembic upgrade head
```

### Disable Automatic Table Creation

```powershell
$env:DISKWISE_AUTO_CREATE_TABLES = "false"
```

Use Alembic migrations to manage database changes in production.

### Storage and Backups

- Keep uploaded FITS files in private storage.
- Back up the configured storage directory.
- Protect trained models and clustering artifacts.
- Restrict access to research data.

### Background Jobs

The current background job system runs inside the backend process.

For multi-worker production deployments, use a durable job queue and shared private artifact storage.

### Model Security

- Never upload untrusted pickle or model artifacts.
- Use application-generated inference artifacts.
- Keep model checkpoints private.
- Prevent unauthorized access to stored research data.

## 10. Frontend Testing

Open PowerShell in the frontend directory.

Install dependencies:

```powershell
npm ci
```

Run TypeScript checks:

```powershell
npm run typecheck
```

Run frontend tests:

```powershell
npm test
```

Build the production frontend:

```powershell
npm run build
```

## 11. Backend Testing

Run these commands from the project root with the virtual environment activated.

### Python Compilation Check

```powershell
python -m compileall -q backend diskwise_core
```

### Run Backend and Scientific Tests

```powershell
python -m pytest -q
```

**Note:** Scientific tests require the packages listed in `requirements.txt`. PyTorch/CUDA-specific tests may be skipped when the required runtime is unavailable.

## 12. New-Data Inference

DISKWISE supports analysing new FITS images using previously completed clustering runs.

Inference requires saved artifacts for:

1. Preprocessing configuration.
2. Trained model.
3. PCA transformation.
4. UMAP transformation.
5. HDBSCAN clustering state.

**Important:** Older clustering runs created before artifact persistence was introduced may need to be executed again.

HDBSCAN approximate prediction assigns new observations to existing clusters. It does not discover new clusters.

API endpoint:

```http
POST /api/inference/predict
```

## 13. Important Documentation

For more technical information, refer to:

| Documentation | Purpose |
|---|---|
| `ARCHITECTURE.md` | Application architecture and system design. |
| `API_DOCUMENTATION.md` | Backend API endpoints and usage. |
| `BUILD_NOTES.md` | Build and installation information. |
| `AUDIT_FIXES.md` | Security fixes and code improvements. |
| `desktop/README.md` | Desktop application setup. |

## 14. Datasets Page – Color Theme

The Datasets page uses a warm metallic gold and deep navy visual theme.

| Element | Color | Hex Code |
|---|---|---|
| Primary Gold | Metallic Gold | `#D6A84F` |
| Hover Gold | Light Gold | `#E8C16A` |
| Background | Deep Navy | Defined by the application theme |

Success and error colors remain visually distinct to communicate their meanings clearly.

## 15. Final Notes

DISKWISE is designed to provide a complete research workflow for astronomical FITS image analysis.

Its main capabilities include:

- Scientific image processing.
- Deep learning and feature extraction.
- Unsupervised clustering.
- Morphological analysis.
- Cluster visualization.
- Validation and robustness testing.
- New-data inference.
- Research reporting.
- Secure dataset and model management.

**Research integrity:** All results must be interpreted within the limitations of the implemented methods. Image morphology and model-space similarity do not independently establish the presence of planets or other physical objects.

---

**DISKWISE – ALMA Protoplanetary Disk Morphology Analysis & Discovery Workspace**