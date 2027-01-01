# syntax=docker/dockerfile:1.7

FROM python:3.12-slim-bookworm AS builder

COPY --from=ghcr.io/astral-sh/uv:0.7 /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

WORKDIR /app

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project


FROM python:3.12-slim-bookworm AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:${PATH}" \
    IMPORT_DATA_ROOT="/var/lib/testtap"

RUN groupadd --gid 10001 testtap \
    && useradd --uid 10001 --gid testtap --no-create-home --shell /usr/sbin/nologin testtap \
    && mkdir -p /app /var/lib/testtap \
    && chown -R testtap:testtap /app /var/lib/testtap

WORKDIR /app

RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-vie \
    && rm -rf /var/lib/apt/lists/*

COPY --from=builder --chown=testtap:testtap /app/.venv /app/.venv
COPY --chown=testtap:testtap backend/app ./backend/app
COPY --chown=testtap:testtap worker ./worker
COPY --chown=testtap:testtap contracts/schemas/exam-import.schema.json ./contracts/schemas/exam-import.schema.json
COPY --chown=testtap:testtap contracts/exams ./contracts/exams

USER testtap

EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=3s --start-period=15s --retries=3 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health/live', timeout=2)"]

CMD ["python", "-m", "uvicorn", "backend.app.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "1", "--proxy-headers", "--forwarded-allow-ips=127.0.0.1,10.0.0.0/8,172.16.0.0/12", "--no-access-log"]
