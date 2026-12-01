# ── Build stage: install Python deps ────────────────────────────────────────
FROM python:3.11-slim-bookworm AS builder

WORKDIR /build
COPY tco_app/requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt


# ── Runtime stage ────────────────────────────────────────────────────────────
FROM python:3.11-slim-bookworm

# System libraries required by kaleido's bundled Chromium renderer.
# kaleido >= 0.2 ships its own headless Chrome binary; these are the shared
# libs it dlopen()s at runtime on Debian Bookworm.
RUN apt-get update && apt-get install -y --no-install-recommends \
        curl \
        fonts-liberation \
        libatk-bridge2.0-0 \
        libatk1.0-0 \
        libcairo2 \
        libcups2 \
        libdrm2 \
        libgbm1 \
        libglib2.0-0 \
        libnspr4 \
        libnss3 \
        libpango-1.0-0 \
        libx11-6 \
        libxcb1 \
        libxcomposite1 \
        libxdamage1 \
        libxext6 \
        libxfixes3 \
        libxkbcommon0 \
        libxrandr2 \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

# Non-root user — defense-in-depth for an internal tool
RUN useradd --create-home --uid 1000 appuser

# Copy pre-built Python packages from builder
COPY --from=builder /install /usr/local

WORKDIR /app

# Copy application source
COPY tco_app/ .

RUN chown -R appuser:appuser /app
USER appuser

EXPOSE 8501

HEALTHCHECK --interval=30s --timeout=10s --start-period=20s --retries=3 \
    CMD curl -sf http://localhost:8501/_stcore/health || exit 1

# .streamlit/config.toml is already in tco_app/ (sets headless=true).
# Explicit flags override any environment-level config for clarity.
CMD ["streamlit", "run", "app.py", \
     "--server.port=8501", \
     "--server.address=0.0.0.0", \
     "--server.headless=true", \
     "--browser.gatherUsageStats=false"]
