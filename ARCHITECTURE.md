# Architecture

```
React UI ──/api──> FastAPI ──> SQLAlchemy (SQLite dev / PostgreSQL prod)
                      │
                      ├── private file storage: raw FITS, processed .npz, features .npz, model checkpoints
                      └── background jobs ──> diskwise_core (science code)
```

## Principles
- **Browser never runs the pipeline.** All science runs in Python behind the API.
- **Science code has no web dependencies** (`diskwise_core`), so it is testable alone and reusable from notebooks.
- **Originals are immutable.** Raw FITS are stored once under a server-generated key; derived data are separate files.
- **Provenance.** Each job stores parameters, seed, status, timestamps and software versions. Clustering runs store the fully resolved config.
- **Nothing automatic is interpretive.** Cluster descriptions are researcher-entered annotations.

## Data model (10 tables)
`datasets` → `images`; `jobs`; `preprocessing_runs`; `model_versions`; `feature_extractions`; `clustering_runs` → `clusters`, `cluster_assignments`; `validation_runs`.
Files hold large arrays; rows hold storage keys only. Deleting a dataset removes its files; deleting a job removes only that job's derived outputs.

## Jobs
FastAPI `BackgroundTasks` with a DB-backed status record (`queued → running → completed|failed|cancelling → cancelled`).
Adequate for one-process academic use. For concurrent users or long GPU jobs, replace with a worker queue (e.g. RQ/Celery);
the worker functions in `backend/app/workers/jobs.py` take only `(session_factory, storage, job_id)`, so they can move unchanged.
Jobs interrupted by a server restart stay in `running` and need manual cleanup (no recovery logic yet).

## Security
Content-validated uploads, size and count limits, content-hash dedup, server-generated filenames, validated storage keys, no path exposure,
HTML report escaping + CSP, CSV formula-injection guard. **No authentication or authorization yet**; model checkpoints are loaded with
`weights_only=True` and are only produced by the server's own training.

## Authentication and researcher data isolation

The API now separates public authentication routes (`/api/auth/*`) from protected research routes. Researchers authenticate with short-lived signed access tokens in HttpOnly cookies and opaque, database-backed refresh sessions. Refresh credentials are stored only as SHA-256 hashes and rotated on refresh. Passwords are stored as PBKDF2-HMAC-SHA256 hashes with unique random salts.

Every research record carries an `owner_id` referencing `users.id`. A SQLAlchemy session criterion scopes reads to the authenticated owner; API-created records and worker-produced artifacts inherit the owner from their parent dataset/job. Researchers receive the `researcher` role by default. Administrator accounts are created through the interactive `python -m backend.create_admin` bootstrap command; administrator-only account management endpoints are not exposed to researchers.

`/api/health` remains unauthenticated for orchestration. Mutating API requests with an Origin header are accepted only from configured `DISKWISE_CORS_ORIGINS`. The backend applies process-local authentication endpoint throttles and per-account failed-login lockout; deployments must additionally configure edge-level/distributed rate limiting.
