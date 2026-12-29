FROM python:3.12.16-slim-bookworm AS base
COPY --from=ghcr.io/astral-sh/uv:0.10.2 /uv /usr/local/bin/uv
ENV UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never PYTHONUNBUFFERED=1 PATH=/app/.venv/bin:$PATH
RUN useradd --create-home app
WORKDIR /app

FROM base AS api
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --cache-dir /root/.cache/uv --locked --no-default-groups --compile-bytecode
RUN install -d -o app -g app /data/artifacts /data/keys
COPY alembic.ini ./
COPY app ./app
USER app
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000 --no-access-log"]

# Chromium, Crawl4AI e strumenti di sviluppo: usata dal worker e dai test.
FROM base AS browser
ENV PLAYWRIGHT_BROWSERS_PATH=/ms-playwright
# Chromium precede le dipendenze Python, così cambiare il lockfile non lo riscarica.
# La versione deve coincidere con quella di playwright in pyproject.toml.
RUN --mount=type=cache,target=/root/.cache/uv \
    apt-get update \
    && apt-get install -y --no-install-recommends libatomic1 \
    && uv tool run playwright@1.66.1 install --with-deps chromium \
    && rm -rf /var/lib/apt/lists/*
RUN chown app:app /app
RUN install -d -o app -g app /data/artifacts /data/keys
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv uv sync --cache-dir /root/.cache/uv --locked --compile-bytecode
USER app
COPY --chown=app:app alembic.ini ./
COPY --chown=app:app app ./app

FROM browser AS worker
CMD ["python", "-m", "app.worker"]

FROM browser AS tests
COPY --chown=app:app tests ./tests
CMD ["pytest"]
