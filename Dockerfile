# PINEAL-HERETIC v2.0 — tek imajlı paket (multi-stage)
# 1. Aşama: frontend derlemesi (Svelte -> statik dist)
# 2. Aşama: Python runtime + FastAPI + Playwright/Chromium (scraper için)

# ---------- Stage 1: frontend ----------
FROM node:22-slim AS frontend
WORKDIR /app/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
# Server secrets must never be embedded in Vite's public VITE_* bundle variables.
RUN npm run build

# ---------- Stage 2: deterministic (0 LLM · 0 Chromium · lightweight) ----------
FROM python:3.11-slim AS deterministic
ENV PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PINEAL_ENV=production \
    PINEAL_PORT=8000 \
    DEBIAN_FRONTEND=noninteractive

WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
COPY requirements-deterministic.txt ./
RUN pip install --default-timeout=300 -r requirements-deterministic.txt

COPY VERSION ./VERSION
COPY backend/ ./backend/
COPY agent_core/ ./agent_core/
COPY config/ ./config/
COPY --from=frontend /app/frontend/dist ./frontend/dist

RUN groupadd --system --gid 10001 app \
    && useradd --system --uid 10001 --gid app --home-dir /app --shell /usr/sbin/nologin app \
    && mkdir -p /app/memory /app/cache /app/vault-data \
    && chown -R app:app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD python -c "\
import os, urllib.request, json, sys; \
port = os.environ.get('PORT') or os.environ.get('PINEAL_PORT') or '8000'; \
r = urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4); \
d = json.loads(r.read()); \
sys.exit(0 if d.get('status') in ('ready', 'degraded') else 1)" || exit 1

CMD ["sh", "-c", "uvicorn backend.api:app --host 0.0.0.0 --port ${PORT:-${PINEAL_PORT:-8000}}"]

# ---------- Stage 3: full (Playwright + Chromium + Retina OSINT) ----------
FROM deterministic AS full
USER root

# Playwright/Chromium için sistem bağımlılıkları
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget gnupg ca-certificates fonts-liberation \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.lock requirements-osint.txt requirements-retina.txt ./
RUN pip install --default-timeout=300 -r requirements.lock
ARG PINEAL_INSTALL_RETINA=1
RUN if [ "$PINEAL_INSTALL_RETINA" = "1" ]; then \
        pip install --default-timeout=300 --upgrade-strategy only-if-needed \
            -r requirements-retina.txt; \
    else \
        echo "PINEAL_INSTALL_RETINA=0 → Retina paketleri kurulmadı (yetenekler dependency_missing döner)"; \
    fi

ARG PLAYWRIGHT_DOWNLOAD_HOST=""
ENV PLAYWRIGHT_DOWNLOAD_HOST=${PLAYWRIGHT_DOWNLOAD_HOST}
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
RUN PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=300000 python -m playwright install --with-deps chromium || \
    (echo "Retrying Playwright download..." && sleep 15 && PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=300000 python -m playwright install --with-deps chromium) || \
    (echo "Retrying Playwright download 2..." && sleep 30 && PLAYWRIGHT_DOWNLOAD_CONNECTION_TIMEOUT=300000 python -m playwright install --with-deps chromium)

RUN chmod -R 0755 /ms-playwright && chown -R app:app /app
USER app

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=15s \
  CMD python -c "\
import os, urllib.request, json, sys; \
port = os.environ.get('PORT') or os.environ.get('PINEAL_PORT') or '8000'; \
r = urllib.request.urlopen(f'http://127.0.0.1:{port}/health', timeout=4); \
d = json.loads(r.read()); \
sys.exit(0 if d.get('status') in ('ready', 'degraded') else 1)" || exit 1

CMD ["sh", "-c", "uvicorn backend.api:app --host 0.0.0.0 --port ${PORT:-${PINEAL_PORT:-8000}}"]
