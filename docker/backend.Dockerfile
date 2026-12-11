ARG PYTHON_IMAGE=python:3.12-slim
ARG UV_IMAGE=ghcr.io/astral-sh/uv:0.11.32
FROM ${UV_IMAGE} AS uv-tools
FROM ${PYTHON_IMAGE}

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PROJECT_ENVIRONMENT=/app/.venv \
    UV_LINK_MODE=copy

WORKDIR /app

COPY --from=uv-tools /uv /uvx /bin/

# Install dependencies first (cached layer, invalidated only on lockfile change)
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-cache --no-dev

COPY alembic.ini ./
COPY backend ./backend
COPY database ./database
COPY agents ./agents

# Run as a non-root user (least privilege)
RUN useradd --create-home --shell /usr/sbin/nologin appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

CMD ["uv", "run", "--no-sync", "uvicorn", "backend.main:app", "--host", "0.0.0.0", "--port", "8000"]
