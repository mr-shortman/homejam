# syntax=docker/dockerfile:1

FROM python:3.12.16-slim-trixie
ENV PATH=/app/node/.venv/bin:$PATH \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON=/usr/local/bin/python3.12 \
    UV_PYTHON_DOWNLOADS=never

# The node does not need restic. It is there to look at a backup, or to bring it back without a server.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates restic \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app/node
COPY node/pyproject.toml node/uv.lock node/.python-version ./
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.13,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev --no-install-project --no-cache
COPY node/src ./src
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.13,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev --no-cache

RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin app
USER app

CMD ["python", "-m", "homejam_node"]
