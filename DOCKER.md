# Docker image

This fork carries a small, reproducible Raspberry Pi-oriented image based on
`python:3.10.20-slim-trixie`.

## Build

```bash
docker build \
  --build-arg APP_VERSION=2.7.0 \
  --build-arg GIT_SHA="$(git rev-parse --short=7 HEAD)" \
  -t gpio2mqtt:test .
```

`APP_VERSION` and `GIT_SHA` become OCI labels, so a deployed image can be tied
back to its source revision. The regular project build helper supplies the same
arguments automatically.

The build has two stages:

- the builder contains GCC and compiles native Python extensions;
- the runtime contains only Python, the virtual environment and `mqtt_io`, with
  no compiler, Poetry installation or APT metadata.

`requirements.docker.txt` is a complete lock of application, transitive and
hardware dependencies. It includes RPi.GPIO, Adafruit Blinka, the MCP23017
driver and pyserial in the same pip resolver run. Update it deliberately and
run the complete test and image suites after every refresh.

The build context excludes Git metadata, local configuration, `.env`, agent
state and Python caches. Never rely on a bind-mounted production configuration
as a build input.

## Runtime dependency installation

The MCP23017 and serial modules supported by this fork need no runtime downloads.
The image still supports mqtt-io's `options.install_requirements` for pure
Python additions, but the minimal runtime deliberately has no native build
toolchain. When adding a module with native dependencies, add its requirements
to `requirements.docker.txt` and rebuild instead of installing them at every
container start. After an offline smoke test, a deployment can set
`options.install_requirements: false`; the library-wide default remains
unchanged.

## Runtime polling

MCP23017 inputs with the same `poll_interval` share one 16-bit GPIO register
read per cycle. Other GPIO modules and interrupt-driven inputs retain their
original polling path. Each MCP23017 instance and each stream uses one executor
worker, avoiding concurrent access to the same hardware.

Stream `read` and `write` flags are honored independently. Their defaults are
both `true`, preserving existing configurations.

## Checks

```bash
pytest mqtt_io/tests
behave --tags '~fixme' mqtt_io/tests/features
pylint -d fixme mqtt_io
mypy --show-error-codes --strict --no-warn-unused-ignores mqtt_io
```

Also build the image for every intended deployment architecture and smoke it
with networking unavailable before changing a production container.
