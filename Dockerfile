# syntax=docker/dockerfile:1
FROM ghcr.io/astral-sh/uv:0.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

# Build the same wheel that is published to PyPI.
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS build
WORKDIR /src
COPY pyproject.toml uv.lock .python-version README.md LICENSE ./
COPY federated_gateway ./federated_gateway
RUN --mount=from=uv,source=/uv,target=/bin/uv uv build --wheel --out-dir /dist

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH=/opt/venv/bin:$PATH

# The pinned base image can lag behind Debian's security fixes. Apply them; the release scan
# fails if a fixable one is still missing.
RUN apt-get update \
    && apt-get upgrade -y --no-install-recommends \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
# Install the locked dependencies, then the wheel on top without re-resolving them.
# The cache mount keeps uv's download cache out of the image.
RUN --mount=from=uv,source=/uv,target=/bin/uv --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project
RUN --mount=from=uv,source=/uv,target=/bin/uv --mount=from=build,source=/dist,target=/dist \
    --mount=type=cache,target=/root/.cache/uv \
    uv pip install --python /opt/venv/bin/python --no-deps /dist/*.whl \
    && rm pyproject.toml uv.lock .python-version \
    && ln -s /opt/venv/lib/python3.12/site-packages/federated_gateway/examples /app/examples

# collectstatic needs settings to load but never uses these values. They exist only in this step.
RUN DJANGO_SECRET_KEY=build-only ANONYMIZATION_KEY=build-only DATABASE_URL=postgres://build@localhost/build \
    GATEWAY_CONFIG_PATH=examples/healthcare.yaml \
    federated-gateway collectstatic --noinput

RUN useradd --system --uid 10001 --no-create-home app
USER 10001

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz/')"

CMD ["federated-gateway", "serve"]
