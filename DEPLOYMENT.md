# DISKWISE — Deployment Guide

## 1. Deployment Status

<badge color="warning">Not yet tested in development</badge>

The deployment configuration files and instructions have been created but have not yet been executed in a development or staging environment.

**Important:** Test the deployment in staging before using it in production.

This guide covers:

- Docker Compose deployment.
- Frontend and backend hosting.
- Database configuration.
- Researcher authentication.
- Administrator account creation.
- Legacy data migration.
- Security requirements.
- Monitoring, recovery, and backups.

---

## 2. Docker Compose Deployment

DISKWISE supports a single-host Docker Compose deployment.

### 2.1 Requirements

Install the following:

- Docker.
- Docker Compose.
- Sufficient disk space for the database and research files.

### 2.2 Configure Environment Variables

Copy the example environment file:

```bash
cp .env.example .env
```

Edit `.env` and configure:

- `POSTGRES_PASSWORD`
- `DISKWISE_DATABASE_URL`
- `DISKWISE_AUTH_SECRET_KEY`
- Other required deployment settings.

Make sure the PostgreSQL password in `DISKWISE_DATABASE_URL` matches `POSTGRES_PASSWORD`.

Never use example passwords or secret values in production.

### 2.3 Start the Application

Run:

```bash
docker compose up --build
```

The application UI will be available at:

`http://localhost:8080`

### 2.4 Backend Startup Process

The backend container performs these operations:

1. Applies database migrations using `alembic upgrade head`.
2. Starts the Gunicorn application server.
3. Runs with one worker.

**Why one worker?**

The application currently uses in-process background jobs. Running multiple backend workers could cause job-state and recovery problems.

The deployment therefore uses one backend worker until a durable job queue is implemented.

### 2.5 Persistent Storage

Docker Compose uses named volumes for:

- PostgreSQL database data.
- Uploaded research files and generated artifacts.

These volumes preserve data when containers are recreated.

Do not remove persistent volumes unless you intentionally want to delete the stored data.

---

## 3. Hosting Options

DISKWISE can be hosted using separate frontend and backend services or through Docker Compose.

### 3.1 Frontend Hosting

The frontend is a static web application.

Build it using:

```bash
cd frontend
npm ci
npm run build
```

The generated production files can be deployed to static hosting platforms such as Vercel or another static web host.

**Important:** Configure `/api` requests to reach the backend through a reverse proxy.

The frontend must be able to communicate with the backend API using the correct production URL.

### 3.2 Backend Hosting

The backend requires persistent storage for research data.

The storage directory is controlled by:

`DISKWISE_STORAGE_DIR`

It contains or references:

- Raw FITS files.
- Processed image arrays.
- Autoencoder checkpoints.
- Other generated research artifacts.

Use persistent disk storage or suitable object storage.

Do not use temporary container storage for important research data.

### 3.3 GPU Requirements

<badge color="info">CPU deployment supported</badge>

GPU acceleration is not assumed.

The deployment image installs CPU-based PyTorch.

A development measurement showed approximately:

- 150 images.
- 128-pixel image size.
- Approximately 4 seconds per training epoch.
- One CPU thread.

These are development measurements, not guaranteed production performance.

For larger datasets or longer training jobs, consider a GPU-enabled hosting environment.

### 3.4 Memory Requirements

UMAP, HDBSCAN, and model loading require memory.

For hundreds of images, plan for several GB of RAM.

Actual memory requirements depend on:

- Number of images.
- Image dimensions.
- Autoencoder architecture.
- Latent-space dimensions.
- UMAP and HDBSCAN settings.
- Number of concurrent operations.

---

## 4. HTTPS and Reverse Proxy Configuration

DISKWISE includes authentication, but public deployments must use HTTPS.

### Required configuration

1. Place a trusted reverse proxy or TLS termination service in front of the application.
2. Enable secure authentication cookies.
3. Restrict frontend origins.
4. Configure trusted proxy behavior correctly.

Set:

```env
DISKWISE_COOKIE_SECURE=true
```

Configure:

```env
DISKWISE_CORS_ORIGINS=https://your-frontend-domain.example
```

Replace the example domain with the actual trusted frontend origin.

### Trusted proxy configuration

The bundled nginx configuration overwrites the `X-Real-IP` header.

When nginx or another trusted reverse proxy sits in front of the API, configure:

```env
DISKWISE_TRUST_PROXY=true
```

Only enable this option when the API is behind a proxy you control.

Never trust arbitrary client-supplied IP headers.

---

# 5. Researcher Authentication and Account Setup

## 5.1 Authentication Overview

DISKWISE uses account-based authentication.

All private research routes require an authenticated researcher session.

Protected resources include:

- Datasets.
- Images.
- Jobs.
- Models.
- Clustering results.
- Validation results.
- Reports.

The following endpoint remains public:

`GET /api/health`

It is used by container orchestration and health checks.

### Researcher accounts

New registrations automatically receive the:

`researcher`

role.

Researchers can access only records owned by their account.

### Administrator accounts

Administrator accounts must be created through an administrative process outside public registration.

Public registration cannot grant administrator privileges.

---

## 5.2 Step 1 — Configure Authentication Secrets

Copy the example environment file if you have not already done so:

```bash
cp .env.example .env
```

Generate a secure authentication secret:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Copy the generated value into `.env`:

```env
DISKWISE_AUTH_SECRET_KEY=your_generated_random_secret
```

Requirements:

- Use a cryptographically random value.
- Use at least 32 characters.
- Keep the value private.
- Never use the example placeholder.
- Do not commit `.env` to GitHub.

The backend rejects the example placeholder.

When `DISKWISE_AUTO_CREATE_TABLES=false`, the backend also requires an explicitly configured stable secret.

---

## 5.3 Step 2 — Configure HTTPS and CORS

For public HTTPS deployments:

```env
DISKWISE_COOKIE_SECURE=true
```

Configure CORS with the exact frontend origin:

```env
DISKWISE_CORS_ORIGINS=https://your-frontend-domain.example
```

Do not use unrestricted wildcard origins for a credentialed authentication setup.

---

## 5.4 Step 3 — Start PostgreSQL and Apply Migrations

Start the PostgreSQL service.

Then apply database migrations:

```bash
python -m alembic upgrade head
```

This updates the database schema to the latest migration version.

The migration process was tested against a fresh SQLite database. PostgreSQL migration behavior has not yet been verified.

Therefore, test PostgreSQL migrations in staging before production deployment.

---

## 5.5 Step 4 — Create the First Administrator

Run:

```bash
python -m backend.create_admin
```

The command interactively asks for:

- Administrator email.
- Administrator password.

The password is entered through the interactive prompt rather than passed directly through the command line.

This helps prevent passwords from appearing in shell command history.

---

## 5.6 Step 5 — Start the Application

Start the backend and frontend using the deployment configuration.

Researchers can then create accounts through:

`/register`

New accounts receive the researcher role automatically.

---

# 6. Authentication Security Details

### 6.1 Authentication Cookies

Authentication credentials are stored in:

- HttpOnly cookies.
- SameSite=Lax cookies.

HttpOnly prevents ordinary JavaScript from reading the authentication cookies.

### 6.2 Token Expiration

| Authentication component | Default behavior |
|---|---|
| Access token | Expires after 15 minutes. |
| Refresh session | Expires after 30 days. |
| Refresh session rotation | Refresh sessions are rotated when used. |
| Logout | Revokes the current refresh session. |

Refresh sessions are stored as hashed values in the database.

### 6.3 Password Security

Passwords use:

`PBKDF2-HMAC-SHA256`

Each password receives a randomly generated salt.

### 6.4 Failed Login Protection

Accounts are temporarily locked after five failed password attempts.

The application also applies process-local IP throttling to:

- Registration.
- Login.
- Refresh endpoints.

These are additional security controls, not complete replacements for a distributed rate limiter.

For public deployment, configure request limits at the reverse proxy.

This is especially important if the application is scaled beyond one backend process.

---

# 7. Existing Database Migration and Legacy Data

## 7.1 Why Legacy Data Is Hidden

The tenant ownership columns are nullable to support safe database upgrades.

When an existing DISKWISE database is upgraded, older research records may have:

`owner_id = NULL`

These records are intentionally hidden from newly registered researchers.

This prevents one researcher from accidentally accessing another researcher's historical data.

### Important

Do not assume that all unowned legacy records belong to the first administrator.

A reviewed ownership migration is required before reusing legacy records.

## 7.2 Claiming Legacy Data

If all unowned legacy research records belong to one person, they can be transferred to the administrator.

First, create the administrator:

```bash
python -m backend.create_admin
```

Then run:

```bash
python -m backend.claim_legacy_data admin@example.org
```

Replace `admin@example.org` with the actual administrator email.

### Confirmation requirement

The command requires typing:

`CLAIM`

This provides an additional confirmation before transferring the records.

### What the command does

- Finds the specified administrator.
- Updates all ten owned research tables.
- Transfers unowned legacy records to that administrator.
- Performs the updates in one database transaction.
- Records an audit event.

### Important safety warning

<badge color="danger">Do not run without reviewing ownership</badge>

Run this command only when all unowned legacy research records belong to the same person.

If records belong to multiple researchers, use a separately reviewed per-owner migration instead.

Do not transfer mixed-ownership research data to one administrator.

---

# 8. Operational Management

## 8.1 Health Check

Endpoint:

`GET /api/health`

The endpoint returns HTTP `503` when the database is unreachable.

This allows Docker or other orchestration systems to detect database connectivity problems.

## 8.2 Database Migrations

Use:

```bash
python -m alembic upgrade head
```

This applies all pending database migrations.

**Verification status:** Fresh SQLite migration testing was completed. PostgreSQL migration testing remains pending.

## 8.3 Logging

The application currently writes logs to standard output.

Logs can be collected through:

- Docker logs.
- Container orchestration logging.
- Host-level log collection.

There is currently no integrated error-monitoring service.

## 8.4 Backups

Back up both:

1. PostgreSQL database.
2. DISKWISE file storage volume.

Both must be backed up together because database records reference files through storage keys.

Example PostgreSQL backup:

```bash
pg_dump -U postgres -d diskwise > diskwise_backup.sql
```

Also create a snapshot or backup of the storage volume.

**Important:** Coordinate database and storage backups so that they represent a consistent point in time. A database-only backup is not sufficient to restore the complete research application.

Test restoration periodically.

---

# 9. Background Job Recovery

DISKWISE currently runs background jobs inside the backend process.

When the backend starts, jobs left in these states are marked as failed:

- `queued`
- `running`

The failure message is:

`Interrupted by a server restart`

This behavior assumes a single backend process.

The recovery behavior can be controlled using:

```env
DISKWISE_RECOVER_JOBS=false
```

Use this setting when the deployment architecture requires recovery to be managed elsewhere.

Do not scale the application to multiple backend processes without reviewing job recovery and coordination behavior.

Before horizontal scaling, implement:

- Durable job queue.
- Shared private storage.
- Reliable worker coordination.
- Distributed job-state management.

---

# 10. Production Deployment Checklist

Use this checklist before making DISKWISE publicly accessible.

## Infrastructure

- [ ] Docker and Docker Compose installed.
- [ ] PostgreSQL configured.
- [ ] Persistent database volume configured.
- [ ] Persistent research storage configured.
- [ ] Sufficient RAM and disk space available.
- [ ] CPU/GPU resources appropriate for the expected workload.

## Authentication

- [ ] Unique `DISKWISE_AUTH_SECRET_KEY` configured.
- [ ] Secret is at least 32 characters.
- [ ] Example secret placeholder replaced.
- [ ] `.env` excluded from Git.
- [ ] Administrator account created securely.
- [ ] Registration and login tested.
- [ ] Researcher account isolation verified.

## Network Security

- [ ] HTTPS enabled.
- [ ] `DISKWISE_COOKIE_SECURE=true` configured.
- [ ] CORS restricted to trusted frontend origins.
- [ ] Reverse proxy configured.
- [ ] `DISKWISE_TRUST_PROXY` enabled only for a trusted proxy.
- [ ] Proxy-level rate limits configured.

## Database and Storage

- [ ] Database migrations tested.
- [ ] PostgreSQL integration verified.
- [ ] Storage volume persistence verified.
- [ ] Backup procedure configured.
- [ ] Database and storage restoration tested.
- [ ] Legacy data ownership reviewed before transfer.

## Application

- [ ] Frontend production build completed.
- [ ] Backend startup verified.
- [ ] Health endpoint tested.
- [ ] FITS upload tested.
- [ ] Preprocessing tested.
- [ ] Training and inference tested.
- [ ] Background job recovery tested.
- [ ] Error handling and logs reviewed.

---

# 11. Current Deployment Limitations

The following items still need verification or improvement.

| Area | Current status |
|---|---|
| Docker Compose files | Written but not executed. |
| PostgreSQL migrations | Not tested. |
| SQLite migrations | Tested against a fresh database. |
| Frontend static hosting | Hosting instructions provided; deployment not verified. |
| Persistent file storage | Required; production configuration must be tested. |
| CPU-based PyTorch | Included in the deployment image. |
| GPU training | Not assumed or guaranteed. |
| Background jobs | In-process; single backend worker. |
| Distributed job queue | Not implemented. |
| Error monitoring | Not integrated. |
| Backup restoration | Needs testing. |
| Public HTTPS deployment | Requires reverse proxy and TLS configuration. |

---

## 12. Final Deployment Assessment

DISKWISE includes deployment instructions for Docker Compose, separate frontend and backend hosting, PostgreSQL, researcher authentication, administrator setup, and persistent storage.

However, the deployment files have not yet been executed in development.

The most important next steps are:

1. Test Docker Compose in a staging environment.
2. Verify PostgreSQL migrations.
3. Test administrator creation and researcher registration.
4. Verify owner-scoped access control.
5. Test persistent FITS and model artifact storage.
6. Verify HTTPS and secure cookie behavior.
7. Test backup and restoration.
8. Test job recovery and deployment restart behavior.

**Production readiness should be confirmed only after these tests have been completed successfully.**