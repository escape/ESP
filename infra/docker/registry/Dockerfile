FROM python:3.11-slim

WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

RUN pip install --no-cache-dir "flask>=3.0,<4.0"

COPY registry_app.py .

RUN useradd --create-home --uid 10001 esp
USER esp

EXPOSE 8000

CMD ["python", "registry_app.py"]
