# Built the same way as Port's own Ocean integrations. Override the base images
# to pin them by digest or to pull them from your own registry.
ARG BASE_BUILDER_PYTHON_IMAGE=ghcr.io/port-labs/port-ocean-base-builder:latest
ARG BASE_RUNNER_PYTHON_IMAGE=ghcr.io/port-labs/port-ocean-base-runner:latest

FROM ${BASE_BUILDER_PYTHON_IMAGE} AS builder

WORKDIR /app
COPY pyproject.toml /app/
RUN poetry lock --no-interaction \
    && poetry install --without dev --no-root --no-interaction --no-ansi --no-cache

FROM ${BASE_RUNNER_PYTHON_IMAGE}

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates openssl libyaml-dev \
    && apt-get upgrade -y \
    && apt-get clean \
    && rm -rf /var/lib/apt/lists/*

RUN groupadd -r appgroup -g 1001 \
    && useradd -r -g appgroup -u 1001 ocean \
    && mkdir -p /tmp/ocean/streaming /tmp/ocean/.config \
    && chmod -R 777 /tmp/ocean

ENV STREAMING_LOCATION=/tmp/ocean/streaming

WORKDIR /app
COPY . /app
COPY --from=builder /app/.venv /app/.venv
RUN ln -s /app/.venv/bin/ocean /usr/bin/ocean && chmod -R a+rX /app

# Numeric, so Kubernetes can enforce runAsNonRoot.
USER 1001

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://localhost:8000/health/live', timeout=4)"]

CMD ["bash", "/app/init.sh"]
