
# ============================================================
# Stage 1: Build React frontend
# ============================================================
FROM node:22-alpine AS frontend-build

WORKDIR /frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund

COPY frontend/ ./
RUN npm run build


# ============================================================
# Stage 2: Install Python dependencies
# ============================================================
FROM python:3.12-slim AS python-deps

WORKDIR /build

RUN apt-get update \
    && apt-get install -y --no-install-recommends build-essential \
    && rm -rf /var/lib/apt/lists/*

RUN python -m venv /opt/venv

ENV PATH="/opt/venv/bin:$PATH"

COPY requirements-prod.txt ./

# Install application dependencies and CPU-only PyTorch.
RUN pip install --no-cache-dir \
    --extra-index-url https://download.pytorch.org/whl/cpu \
    -r requirements-prod.txt


# ============================================================
# Stage 3: Production runtime
# ============================================================
FROM python:3.12-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/opt/venv/bin:$PATH" \
    DISKWISE_FRONTEND_DIST=/app/frontend/dist \
    DISKWISE_STORAGE_DIR=/data/storage

WORKDIR /app

# Runtime library required by scientific Python packages.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgomp1 \
    && rm -rf /var/lib/apt/lists/*

# Copy installed Python environment.
COPY --from=python-deps /opt/venv /opt/venv

# Copy backend and scientific pipeline.
COPY backend/ ./backend/
COPY diskwise_core/ ./diskwise_core/
COPY migrations/ ./migrations/
COPY alembic.ini ./

# Copy compiled React frontend.
COPY --from=frontend-build /frontend/dist/ ./frontend/dist/

# Create non-root application user and storage directory.
RUN useradd --create-home --uid 10001 app \
    && mkdir -p /data/storage \
    && chown -R app:app /app /data

USER app

EXPOSE 10000

# One worker: current background jobs use process-local execution.
CMD ["sh", "-c", "uvicorn backend.app.main:create_app --factory --host 0.0.0.0 --port ${PORT:-10000} --workers 1"]
