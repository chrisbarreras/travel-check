# The Travel Check API image (specs/006-risk-api research R8). Build from the repository root:
#   docker build -f api/Dockerfile -t travel-check-api .
# The database is copied in from api/data/travelcheck.duckdb: in CI, the private release
# asset (checked against api/data.lock.json); in the image test, the fixture database.
FROM python:3.13-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1

RUN pip install --no-cache-dir uv==0.13.9 \
    && useradd --create-home --uid 10001 app

WORKDIR /app
COPY pipeline/pyproject.toml pipeline/README.md pipeline/
COPY pipeline/src pipeline/src
COPY api/pyproject.toml api/uv.lock api/
COPY api/src api/src
RUN cd api && uv sync --locked --no-dev --no-editable \
    && rm -rf /root/.cache

COPY api/data/travelcheck.duckdb /app/data/travelcheck.duckdb
RUN chown -R app:app /app/data

USER app
ARG GIT_COMMIT=unknown
ENV GIT_COMMIT=${GIT_COMMIT} \
    TRAVELCHECK_ORIGINS=https://chrisbarreras.github.io \
    TRAVELCHECK_CLIENT_HEADER=cf-connecting-ip \
    TRAVELCHECK_DB=/app/data/travelcheck.duckdb \
    PATH="/app/api/.venv/bin:${PATH}" \
    PORT=8000
EXPOSE 8000
# One worker: the free tier has 0.1 CPU and 512 MB. The request limits read the client
# address from X-Forwarded-For themselves (the entry the host's proxy appends), so uvicorn's
# proxy handling, which would trust a client-sent first entry, is off.
CMD ["sh", "-c", "exec uvicorn --factory travelcheck_api.app:create_app --host 0.0.0.0 --port ${PORT} --workers 1 --no-proxy-headers"]
