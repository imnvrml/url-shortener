# syntax=docker/dockerfile:1
FROM python:3.15-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --upgrade pip && pip install -r requirements.txt

COPY src/ ./src/

# Run as an unprivileged user; /data holds the SQLite database.
RUN useradd --system --uid 10001 --no-create-home appuser \
    && mkdir -p /data \
    && chown appuser /data
USER appuser

# Configuration is read from the environment. Secrets (ADMIN_TOKEN) are never
# baked into the image: pass them at run time with -e or --env-file.
ENV PYTHONPATH=/app/src \
    HOST=0.0.0.0 \
    PORT=8000 \
    DATABASE_PATH=/data/url_shortener.db \
    LOG_LEVEL=INFO

EXPOSE 8000
VOLUME ["/data"]

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen('http://127.0.0.1:' + os.environ.get('PORT', '8000') + '/v1/health', timeout=2)"

CMD ["python", "-m", "url_shortener"]
