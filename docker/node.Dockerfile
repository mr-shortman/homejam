# syntax=docker/dockerfile:1

FROM python:3.12.16-slim-trixie
ENV PATH=/app/node/.venv/bin:$PATH \
    DENO_DIR=/tmp/deno \
    XDG_CACHE_HOME=/tmp/cache \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_PYTHON=/usr/local/bin/python3.12 \
    UV_PYTHON_DOWNLOADS=never

# ffmpeg measures the loudness of songs. The node does not need restic: it is there to look at a backup, or to bring it back without a server.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates ffmpeg restic \
    && rm -rf /var/lib/apt/lists/*

# For yt-dlp, as in the image of the server.
COPY --from=denoland/deno:bin-2.9.8 /deno /usr/local/bin/deno

WORKDIR /app/node
COPY node/pyproject.toml node/uv.lock node/.python-version ./
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.13,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev --no-install-project --no-cache
COPY node/src ./src
RUN --mount=from=ghcr.io/astral-sh/uv:0.13.13,source=/uv,target=/usr/local/bin/uv uv sync --frozen --no-dev --no-cache

RUN useradd --uid 1000 --create-home --shell /usr/sbin/nologin app
USER app

CMD ["python", "-m", "homejam_node"]
