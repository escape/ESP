FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

# Install dependencies first so the layer caches across source changes.
COPY pyproject.toml README.md ./
COPY esp ./esp
RUN pip install --no-cache-dir --no-install-recommends .

COPY schemas ./schemas
COPY dashboard ./dashboard
COPY data ./data

RUN useradd --create-home --uid 10001 esp \
    && mkdir -p /data \
    && chown -R esp:esp /data /app

USER esp

ENV ESP_DB=/data/esp.db \
    ESP_SIGNING_KEY=/app/data/demo/esp-dev.key \
    ESP_PUBLIC_KEY=/app/data/demo/esp-dev.pub

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=3s --start-period=5s --retries=3 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health').status==200 else 1)"

CMD ["uvicorn", "esp.api:app", "--host", "0.0.0.0", "--port", "8000"]
