FROM python:3.12-slim AS builder

ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1

COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv

WORKDIR /app

COPY pyproject.toml ./
RUN uv venv /app/.venv && \
    uv pip install --python /app/.venv/bin/python --no-cache \
        "fastapi>=0.115" "uvicorn[standard]>=0.32" "pydantic>=2.10" \
        "pydantic-settings>=2.7" "sqlmodel>=0.0.22" "asyncpg>=0.30" \
        "redis>=5.2" "ollama>=0.4" "langfuse>=2.50" \
        "opentelemetry-api>=1.29" "opentelemetry-sdk>=1.29" \
        "opentelemetry-instrumentation-fastapi>=0.50b0" "pyyaml>=6.0" "httpx>=0.28"

COPY src ./src
COPY config ./config
COPY alembic.ini ./
COPY migrations ./migrations

# ---- runtime ----
FROM python:3.12-slim

ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

COPY --from=builder /app /app

EXPOSE 8080

CMD ["uvicorn", "edututor_api.main:app", "--host", "0.0.0.0", "--port", "8080", "--app-dir", "/app/src"]
