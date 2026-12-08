# Docker image

This fork carries a small, reproducible Raspberry Pi-oriented image based on
`python:3.10.20-slim-trixie`.

## Current release v0.1.4

| Item | Value |
|---|---|
| Upstream application baseline | mqtt-io 2.7.0 |
| Fork release | `v0.1.4` |
| Fixed image | `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.4` |
| Additional registry tags | `latest`, `master` (not used by the stack) |
| Registry manifest | `sha256:88b5410deb32df40680a7b344c6d2e53ee9dd9c649a372d79222ebb8ce8c8569` |
| Deployment architecture | `linux/arm64` |
| Portainer | 3.1.0, stack 4, endpoint 2, service `gpio2mqtt` |

Observed registry and acceptance evidence is recorded in
[`deploy/release-v0.1.4.md`](deploy/release-v0.1.4.md).

The fixed tag identifies one reviewed source revision. The image's
`org.opencontainers.image.version` label is `v0.1.4` and its
`org.opencontainers.image.revision` label is the full source Git SHA. The stack
uses the fixed tag so a later `latest` push cannot change the next recreation.

## Build

```bash
docker build \
  --build-arg APP_VERSION=v0.1.2 \
  --build-arg GIT_SHA="$(git rev-parse HEAD)" \
  -t shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2 .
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

### Historical v0.1.2 native arm64 publication

The v0.1.2 release used a committed Git archive and a native Pi build because
shed-storage lacked an arm64 emulator. The automated release route below now
provides amd64 and arm64 on shed-storage. For a native Pi build, confine instructions to a temporary cgroup
on CPU 3 at one CPU and remove the nested `buildkit` cgroup afterward; do not
start an uncapped or duplicate build.

Authenticate to Gitea with the package-capable token from Vaultwarden through
`--password-stdin`, never through command-line arguments or a committed file.
Publish the fixed and floating tags together:

```bash
docker buildx build \
  --platform linux/arm64 \
  --build-arg APP_VERSION=v0.1.2 \
  --build-arg GIT_SHA=<full-release-sha> \
  -t shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2 \
  -t shed-git.flissinger.com/donald/gpio2mqtt:latest \
  -t shed-git.flissinger.com/donald/gpio2mqtt:master \
  --push .
```

Inspect the resulting arm64 manifest and labels. Before the Portainer update,
pull only `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2` on the Pi; do not
pull every image in the stack.

## Automated releases with builddocker.sh

After committing the intended fork source on `master`, use the maintained
wrapper instead of the former upstream-reset workflow:

```bash
sudo /mnt/storage/projects/scripts/build-gpio2mqtt-custom-docker.sh \
  --force --target=both
```

Pass `--tag=vX.Y.Z` when recovering from a Docker-only tag or when the next
version cannot be inferred. The wrapper builds `linux/amd64,linux/arm64` by
default. `builddocker.sh` installs missing ARM binfmt support through a
fixed-digest helper image; `BINFMT_AUTO_INSTALL=false` disables that host change.

The wrapper sets `POST_BUILD_DEPLOY_SCRIPT` to
`deploy-gpio2mqtt-portainer.sh`. The hook uses the amd64 image as a disposable
helper and performs these steps entirely through Portainer:

1. Pull only the new fixed image through
   `POST /api/endpoints/2/docker/images/create`.
2. Save a mode-0600 stack snapshot and update only the gpio2mqtt image scalar
   with the original `Env`, `prune: false` and `pullImage: false`.
3. Wait for asynchronous container replacement, compare all container IDs, verify health, the full OCI revision, MQTT startup
   and all three Home Assistant contacts.
4. Restore the saved stack and verify the old container if acceptance fails.

Every release therefore updates the stack to a new **fixed version** while also
publishing `latest` and `master`. This gives automatic updates without making a
floating tag the deployment record. A failed hook makes the build fail.

Automated-release snapshots live in `/root/.gpio2mqtt-release` on the build host.
Only the disposable deployment helper runs as root to access this mode-0700
directory; the application image retains its `mqtt_io` user. Revision validation
uses container labels; Portainer rejects the encoded image-inspection route.
The already-published v0.1.3 has a seven-character revision label, accepted only
for that version; subsequent builds supply the full Git SHA.
The earlier manual v0.1.2 snapshot, helper and venv remain on cupboard-dockers.
See the [build and deployment runbook](https://shed-git.flissinger.com/donald/scripts/src/branch/master/GPIO2MQTT.md)
for the hook and binfmt details.

### Rollback for an automated release

Set the Portainer key through the broker helper and run the existing rollback
CLI in a release image. For example, to restore the snapshot captured before
`v0.1.4` on shed-storage:

```bash
export PORTAINER_API_KEY="$(/mnt/storage/projects/scripts/portainer-api-key.sh)"
docker run --rm -i --network host --user root \
  -e PORTAINER_API_KEY \
  -e PYTHONPATH=/mnt/storage/projects/gpio2mqtt \
  -v /mnt/storage/projects:/mnt/storage/projects:ro \
  -v /root/.gpio2mqtt-release:/root/.gpio2mqtt-release \
  shed-git.flissinger.com/donald/gpio2mqtt:v0.1.4 \
  venv/bin/python \
  /mnt/storage/projects/gpio2mqtt/deploy/portainer/gpio2mqtt_stack.py rollback \
  --backup /root/.gpio2mqtt-release/v0.1.4-before.json
```

Do not use `latest` for this command: the rollback helper and snapshot belong to
a specific release. Verify container health and MQTT afterwards.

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
worker, avoiding concurrent access to the same hardware instance.

Stream `read` and `write` flags are honored independently. Their defaults are
both `true`, preserving existing configurations.

## Portainer deployment

The helper `deploy/portainer/gpio2mqtt_stack.py` uses the installed Portainer
3.1.0 API at `https://cupboard-dockers.flissinger.com:9443/api`. Run it on the Pi
with the existing root-only `/root/.portainer-agent/api-key`. It prints only
sanitized identifiers, image names and comparison results. Raw stack content and
`Env` values are never printed or committed.

A plan writes a mode-0600 rollback snapshot in a new root-only directory outside
Git and validates the current stack, service and old image:

```bash
python3 deploy/portainer/gpio2mqtt_stack.py plan \
  --backup /root/.gpio2mqtt-release/v0.1.2-before.json
```

Apply after reviewing that plan. Apply requires the snapshot to exist and aborts
if the live stack has drifted since it was captured:

```bash
python3 deploy/portainer/gpio2mqtt_stack.py apply \
  --backup /root/.gpio2mqtt-release/v0.1.2-before.json
```

The helper fetches `GET /api/stacks/4` and `GET /api/stacks/4/file`, changes only
the gpio2mqtt service image and sends the complete existing `Env` with
`prune: false` and `pullImage: false` to
`PUT /api/stacks/4?endpointId=2`. The pre-pulled fixed image is therefore the only
new image used; no stack-wide pull or prune is requested.

## Acceptance and rollback

Verify:

- container health and the expected image ID, release version label and full Git SHA;
- `pip check` and MCP23017/serial requirement checks with `--network none`;
- no GCC and no runtime dependency installation in the logs;
- one MQTT/mTLS connection and no reconnect loop;
- initial Home Assistant states for `kitchen_backdoor`, `hallway_frontdoor` and
  `bathroom_window`;
- all other stack image references and container identities are unchanged;
- a `/proc` CPU sample, because Docker stats on this host has reported roughly
  100% CPU together with zero memory and is not reliable.

Do not force a door transition or actuate a lock as part of acceptance. A normal
transition can be checked if one happens during the validation window.

The pre-update image `megapearl/gpio2mqtt:latest` and its image ID remain on the
Pi. If acceptance fails, restore the saved stack and original environment through
the same API, again without pull or prune:

```bash
/root/.gpio2mqtt-release/venv/bin/python \
  /root/.gpio2mqtt-release/gpio2mqtt_stack.py rollback \
  --backup /root/.gpio2mqtt-release/v0.1.2-before.json
```

The helper and its minimal PyYAML venv are retained beside the snapshot, so this
command does not depend on temporary files. Repeat the critical container and
MQTT checks after rollback. Do not delete the old image, rollback snapshot or any
backup as part of the release.

## Checks

```bash
pytest mqtt_io/tests deploy/tests
behave --tags '~fixme' mqtt_io/tests/features
pylint -d fixme mqtt_io
mypy --show-error-codes --strict --no-warn-unused-ignores mqtt_io
```

Also build the image for every intended deployment architecture and smoke it
with networking unavailable before changing a production container.
