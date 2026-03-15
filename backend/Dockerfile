# =============================================================================
# Chimera V2 — Hugging Face Spaces Dockerfile
# Passes all three HF container gates:
#   1. UID 1000 mandate (non-root user with directory ownership)
#   2. Port 7860 (hard requirement, non-negotiable)
#   3. Playwright /dev/shm fix (injected at browser launch in main.py)
# =============================================================================

FROM python:3.11-slim

# ── Non-root user (MUST be created before any chown or USER switch) ───────────
# HF runs all containers as UID 1000. Writing to a root-owned directory
# = instant PermissionError = dead API on first DB or .pkl write.
RUN useradd -m -u 1000 user

# ── OS-level dependencies (root stage — before USER switch) ──────────────────
RUN apt-get update && apt-get install -y --no-install-recommends \
    wget \
    gnupg \
    libglib2.0-0 \
    libnss3 \
    libnspr4 \
    libatk1.0-0 \
    libatk-bridge2.0-0 \
    libcups2 \
    libdrm2 \
    libxkbcommon0 \
    libxcomposite1 \
    libxdamage1 \
    libxfixes3 \
    libxrandr2 \
    libgbm1 \
    libasound2 \
    libpango-1.0-0 \
    libcairo2 \
    libxshmfence1 \
    libx11-xcb1 \
    fonts-liberation \
    fonts-noto \
    gcc \
    && rm -rf /var/lib/apt/lists/*

# ── Working directory — set and own BEFORE user switch ───────────────────────
WORKDIR /code
RUN chown -R 1000:1000 /code

# ── Python dependencies (pip install as root = system-wide, cleaner) ─────────
COPY ./requirements.txt /code/requirements.txt
RUN pip install --no-cache-dir --upgrade pip && \
    pip install --no-cache-dir -r /code/requirements.txt

# ── Playwright Chromium (root stage: --with-deps works cleanly here) ─────────
RUN playwright install --with-deps chromium

# ── Switch to UID 1000 — everything after this runs unprivileged ──────────────
USER user
ENV HOME=/home/user \
    PATH=/home/user/.local/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# ── Application source (chown ensures user 1000 can write to it) ─────────────
COPY --chown=1000:1000 . /code

# ── Ephemeral model storage (owned by user 1000) ─────────────────────────────
# NOTE: These directories are wiped on Space restart. Accepted for demo tier.
RUN mkdir -p /code/tenant_models

# ── Port 7860 — HF will reject any other value ───────────────────────────────
EXPOSE 7860

# ── Launch ────────────────────────────────────────────────────────────────────
# --workers 1 is NOT a mistake. SHAP TreeExplainer + joblib .pkl pipelines
# are not fork-safe. Two workers = corrupted ML state mid-inference.
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "7860", "--workers", "1"]
