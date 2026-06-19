# iKnow — AI Edu Tutor — Phase A demo image.
# Self-contained: serves the API + embedded demo UI on one port, zero external infra.
#
# IMPORTANT: build context is the REPO ROOT (so curriculum packs are included):
#   docker build -f apps/api/Dockerfile -t iknow-api .
#   docker run -p 8000:8000 -v iknow_data:/app/apps/api/data iknow-api
# Or just: docker compose up   (see docker-compose.yml at repo root)
FROM python:3.12-slim

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PYTHONUNBUFFERED=1 \
    PATH="/app/apps/api/.venv/bin:$PATH"

WORKDIR /app/apps/api

# Dependency layer (cached): copy only lockfiles first.
COPY apps/api/pyproject.toml apps/api/uv.lock ./
RUN uv sync --frozen --no-install-project --no-dev

# App source + curriculum packs (loader resolves ../../packages/curriculum-packs).
COPY apps/api/src ./src
# Alembic migrations (run via the Fly release_command before each deploy).
COPY apps/api/alembic.ini ./alembic.ini
COPY apps/api/alembic ./alembic
COPY packages /app/packages
RUN uv sync --frozen --no-dev

RUN mkdir -p /app/apps/api/data
VOLUME ["/app/apps/api/data"]

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=5s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://localhost:8000/api/health').status==200 else 1)"

CMD ["uvicorn", "edututor_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
