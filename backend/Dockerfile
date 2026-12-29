# syntax=docker/dockerfile:1.7

FROM python:3.12-slim AS base

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# tesseract-ocr powers the OCR step in the auto-KYC pipeline (PR auto-kyc).
# `ron` is the Romanian language pack — without it OCR on Romanian IDs is
# unreliable. apt-get is needed only for these two; bcrypt/cryptography/pillow
# ship wheels on slim so we don't need their build deps.
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-ron \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .

# Unprivileged runtime user — uvicorn and Tesseract (which parses
# user-supplied KYC images) must not run as root. The app user owns /app so
# UPLOAD_DIR (./uploads by default) stays writable.
RUN useradd --create-home --shell /usr/sbin/nologin app \
    && chown -R app:app /app
USER app

# Railway / Fly inject $PORT at runtime — fall back to 8000 for local docker.
ENV PORT=8000
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import os,urllib.request; urllib.request.urlopen(f\"http://127.0.0.1:{os.environ.get('PORT','8000')}/api/v1/health\", timeout=4)" || exit 1

# `alembic upgrade head` runs at boot so the schema is always migrated
# against whatever DATABASE_URL is configured for the deploy.
# NB: with >1 replica (or rolling deploys) two containers can race this —
# MariaDB DDL is non-transactional. Keep the service at 1 replica, or move
# the upgrade to a pre-deploy step (Railway: "Pre-deploy command").
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT} --log-level ${LOG_LEVEL:-info}"]
