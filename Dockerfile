# Build from the repository root: docker build -t mock-ota-api .
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY ota_api/ ota_api/

RUN useradd --create-home --uid 10001 ota
USER ota

ENV HOST=0.0.0.0 \
    PORT=8003
EXPOSE 8003

HEALTHCHECK --interval=10s --timeout=3s --retries=3 \
    CMD python -c "import os, urllib.request; urllib.request.urlopen(f'http://127.0.0.1:{os.environ[\"PORT\"]}/health', timeout=2)"

CMD ["python", "-m", "ota_api"]
