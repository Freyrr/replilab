FROM python:3.12.16-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.10.2 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH
RUN useradd --create-home app
WORKDIR /app
COPY pyproject.toml uv.lock ./

FROM base AS runtime
RUN --mount=type=cache,target=/root/.cache/uv uv sync --cache-dir /root/.cache/uv --locked --no-default-groups --compile-bytecode
COPY demo_app ./demo_app
USER app
CMD ["uvicorn", "demo_app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS test
RUN --mount=type=cache,target=/root/.cache/uv uv sync --cache-dir /root/.cache/uv --locked --compile-bytecode
COPY demo_app ./demo_app
COPY tests ./tests
CMD ["sh", "-c", "ruff check --no-cache . && ruff format --no-cache --check . && pytest -p no:cacheprovider"]
