FROM python:3.10.20-slim-trixie AS base

ENV LANG=C.UTF-8 \
    LC_ALL=C.UTF-8 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1


FROM base AS build

# Native extensions are built here so no compiler or build headers end up in
# the runtime image.
RUN apt-get update \
    && apt-get install -y --no-install-recommends gcc libc6-dev \
    && rm -rf /var/lib/apt/lists/*

COPY requirements.docker.txt /tmp/requirements.docker.txt
RUN python -m venv /home/mqtt_io/venv \
    && /home/mqtt_io/venv/bin/pip install --no-cache-dir wheel==0.48.0 \
    && /home/mqtt_io/venv/bin/pip install --no-cache-dir \
        -r /tmp/requirements.docker.txt


FROM base AS runtime

ARG APP_VERSION=2.7.0
ARG GIT_SHA=unknown
LABEL org.opencontainers.image.title="gpio2mqtt" \
      org.opencontainers.image.description="GPIO, sensors and serial streams to MQTT" \
      org.opencontainers.image.source="https://github.com/megapearl/gpio2mqtt" \
      org.opencontainers.image.version="${APP_VERSION}" \
      org.opencontainers.image.revision="${GIT_SHA}"

RUN useradd -m -s /bin/bash mqtt_io
USER mqtt_io
WORKDIR /home/mqtt_io

COPY --from=build --chown=mqtt_io:mqtt_io /home/mqtt_io/venv ./venv
COPY --chown=mqtt_io:mqtt_io mqtt_io mqtt_io

CMD ["venv/bin/python", "-m", "mqtt_io", "/config.yml"]
