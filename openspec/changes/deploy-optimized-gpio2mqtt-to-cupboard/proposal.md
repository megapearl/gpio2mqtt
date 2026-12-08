# Proposal

## Why

The running cupboard image contains upstream 2.7.0 code while both Git remotes
were still at 2.6.0, and its image was pulled from Docker Hub as
`megapearl/gpio2mqtt:latest`. The validated source optimizations now need a
traceable fork release, an internal registry image and a narrowly scoped
Portainer deployment that does not refresh unrelated cupboard services.

## What Changes

- Record the completed source work from commits `c24202f` and `bd12cc8` as the
  deployment baseline, including its tests and offline image evidence.
- Document the fork's behavior and packaging differences from
  `flyte/mqtt-io`, including compatibility boundaries for native modules.
- Extend `README.md`, `README.md.j2`, `DOCKER.md` and the changelog with the
  Gitea image name, fixed release tag, Portainer procedure and rollback route.
- Build the committed source for `linux/arm64` and publish
  `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2`, with `latest` and `master`
  as additional registry tags only; the stack uses the fixed release tag.
- Add a secret-safe Portainer 3.1.0 deployment helper that reads stack 4 and its
  current environment, changes only the gpio2mqtt image and updates endpoint 2
  through the API with `prune: false` and `pullImage: false`.
- Pre-pull only the target image, verify the container, MQTT reconnect and door
  contacts, and retain the previous Docker Hub image and stack file for rollback.
- **BREAKING** for users adding native modules at runtime: the minimal image has
  no compiler. Native requirements must be added to `requirements.docker.txt`
  and built into the image; the current MCP23017 and serial paths need no runtime
  downloads. Pure-Python runtime installation remains available.

## Capabilities

### New Capabilities

- `optimized-gpio-runtime`: MCP23017 polling and bounded hardware access, plus
  independent stream read/write behavior, without changing MQTT payloads.
- `reproducible-container-images`: locked, multi-stage image builds and fixed,
  traceable releases published to the internal Gitea registry.
- `portainer-deployment`: preservation of the existing cupboard stack and a
  verified, reversible deployment of only the gpio2mqtt service through the API.

### Modified Capabilities

None; this project has no existing capability specifications.

## Impact

- Existing source and tests in `mqtt_io/`, the Dockerfile and dependency lock.
- Project documentation, OpenSpec and a new deployment helper/runbook.
- Gitea repository and package registry under `donald/gpio2mqtt`.
- Portainer 3.1.0 at `cupboard-dockers`, stack 4 on endpoint 2, service
  `gpio2mqtt` only. Other stack services and their image tags MUST remain
  unchanged.
- Home Assistant consumers of the three MCP23017 door/window contacts and the
  EMQX mTLS connection. No MQTT topic, payload, discovery or retained-message
  contract changes are intended.
- The previous local image `megapearl/gpio2mqtt:latest` remains available as
  the rollback image; no production credentials or stack files enter Git.

## Fork Delta from flyte/mqtt-io

The following are fork-owned changes, not claims about upstream behavior:

- Preinstall RPi.GPIO, Adafruit Blinka/MCP230xx and pyserial in one coherent,
  fully pinned Docker dependency set.
- Replace Poetry export and runtime compilation with a two-stage build that
  leaves GCC, build headers, Poetry and APT metadata out of the runtime image.
- Add OCI source/version/revision labels and exclude local configuration,
  secrets, agent state, Git metadata and caches from the build context.
- Batch same-interval MCP23017 input polling into one 16-bit register read and
  serialize access to each MCP23017 instance and stream with one executor worker.
- Honor `stream_modules.read` and `.write` independently and cover all four
  combinations with regression tests.
- Add Docker/runtime documentation, tox test coverage and this OpenSpec root;
  do not restore upstream workflows that publish PyPI or `flyte/mqtt-io` images.

The following belong to the upstream 2.7.0 baseline rather than the fork delta:

- Stream reconnect support and `retry_interval`.
- Integer parsing of `MQTT_IO_PORT` and the event-loop compatibility fix.
- `importlib.metadata` requirement inspection and the SHT4x address option.
- Python 3.9+ metadata and the upstream Python 3.10.20 Trixie base image.
