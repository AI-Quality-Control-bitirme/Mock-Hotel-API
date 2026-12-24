# Build from the repository root: docker build -t mock-ota-api .
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ota_api/ ota_api/
COPY docker-entrypoint.sh /docker-entrypoint.sh
RUN chmod +x /docker-entrypoint.sh

ENV HOST=0.0.0.0 \
    PORT=8003 \
    DATABASE_PATH=/data/ota.sqlite3 \
    CATALOG_PATH=/data/catalog.json \
    ADMIN_SERVICE_URL=http://admin-backend:8001
EXPOSE 8003

HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=2)"

ENTRYPOINT ["/docker-entrypoint.sh"]
