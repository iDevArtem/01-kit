FROM python:3.12-slim AS base
FROM base AS builder
WORKDIR /build
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_PYTHON_DOWNLOADS=never UV_LINK_MODE=copy
COPY backend/pyproject.toml backend/uv.lock ./
RUN --mount=type=cache,target=/root/.cache \
    python -m pip install --disable-pip-version-check uv==0.11.28 \
    && uv sync --locked --no-dev --no-install-project

FROM base AS runtime
RUN groupadd --gid 10001 kit && useradd --uid 10001 --gid 10001 --create-home --no-log-init --shell /usr/sbin/nologin kit \
    && mkdir -p /data/objects /data/backups && chown -R kit:kit /data
ENV PATH="/opt/venv/bin:${PATH}" PYTHONPATH=/app/backend/src PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app/backend
COPY --from=builder /opt/venv /opt/venv
COPY product.json kit.toml /app/
COPY backend/src/ src/
COPY backend/migrations/ migrations/
RUN --network=none python -c "from product.runtime import main"
USER 10001:10001
ENTRYPOINT ["python","-m","product.runtime"]

FROM runtime AS worker
HEALTHCHECK --interval=15s --timeout=8s --start-period=210s \
    CMD ["python","-m","product.runtime","worker-health"]
CMD ["worker"]

FROM runtime AS api
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=210s \
    CMD ["python", "-c", "import http.client; c = http.client.HTTPConnection('127.0.0.1',8000,timeout=4); c.request('GET','/health/ready'); raise SystemExit(c.getresponse().status != 200)"]
CMD ["api"]
