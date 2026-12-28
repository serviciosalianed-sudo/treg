# Self-hosted registry image (Dokploy, Docker Compose or any container host).
# Stage 1 builds the dashboard (Node only at build time); stage 2 is the locked Python server.
FROM node:22-bookworm-slim AS dashboard
WORKDIR /app
COPY frontend ./frontend
COPY src/treg/web ./src/treg/web
COPY scripts/build-dashboard.sh ./scripts/build-dashboard.sh
RUN bash scripts/build-dashboard.sh

FROM python:3.12-slim-bookworm
COPY --from=ghcr.io/astral-sh/uv:0.12.3 /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy PATH="/app/.venv/bin:$PATH" PORT=18790 TREG_DRY_RUN=true
WORKDIR /app
COPY pyproject.toml uv.lock README.md LICENSE hatch_build.py ./
COPY src ./src
COPY --from=dashboard /app/src/treg/web/dashboard ./src/treg/web/dashboard
COPY --from=dashboard /app/src/treg/web/vendor ./src/treg/web/vendor
RUN apt-get update \
  && apt-get install -y --no-install-recommends gcc libc6-dev \
  && uv sync --locked --no-dev --extra server \
  && apt-get purge -y --auto-remove gcc libc6-dev \
  && rm -rf /var/lib/apt/lists/*
RUN useradd --system --uid 10001 treg && chown -R treg /app
USER treg
EXPOSE 18790
HEALTHCHECK --interval=30s --timeout=5s --start-period=40s --retries=3 \
  CMD python -c "import os,urllib.request;urllib.request.urlopen('http://127.0.0.1:%s/salud'%os.environ.get('PORT','18790'),timeout=4)"
# Schema first (idempotent), then serve. Keys and URLs come from the environment, never from the image.
CMD ["sh", "-c", "python -m treg upgrade && exec python -m treg"]
