# Design

## Context

See `proposal.md` for motivation and the fork-owned delta. Source commits
`c24202f` and `bd12cc8` are already on both Git remotes. Their Python suites pass,
and local test images passed offline smoke checks on amd64 and native arm64.
The arm64 test image is 182,805,732 bytes versus 399,068,397 bytes for the running
image.

Portainer reports version 3.1.0 and a valid certificate without `--insecure`.
The managed target is stack 4 on endpoint 2. The existing gpio2mqtt container
uses local Docker Hub image ID `593ac962ad24db136e8e59e52fb2511b2940e44183300d76b6e75965f592c40e`.
The running container has no stream modules and three default-interval MCP23017
inputs. A `/proc` sample measured 6.1% CPU; Docker stats is unreliable here because
it simultaneously reports approximately 100% CPU and zero memory.

The build host's buildx instance has no arm64 emulation. Native Pi builds work,
but need a temporary cgroup confining build instructions to CPU 3 at one CPU so
the other cupboard workloads retain capacity.

## Goals / Non-Goals

**Goals:**

- Make one fixed, source-labelled arm64 release available from Gitea.
- Make the API update atomic from the repository's perspective: validate current
  state, preserve all stack data and change only one image reference.
- Keep raw secrets on the Pi and produce sanitized repository documentation.
- Verify both infrastructure and consumer behavior before marking the change done.

**Non-Goals:**

- Do not change MQTT topics, payloads, discovery, TLS credentials or contact pins.
- Do not update the kitchen installation, other cupboard images or Portainer.
- Do not change MCP interrupt semantics without hardware-specific tests.
- Do not delete the previous image, local test images or any backup.
- Do not commit production compose files, environment files or registry/API keys.

## Decisions

### Fixed fork release v0.1.2

Publish `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2` and also `latest` and
`master` for registry continuity. Use only `v0.1.2` in the stack. `APP_VERSION`
records `v0.1.2`; `GIT_SHA` records the exact source commit. This distinguishes
fork releases from upstream mqtt-io 2.7.0 while retaining that baseline in the
Python package metadata.

Alternative considered: deploy `latest`. Rejected because a later registry push
would silently change the next recreation and obscure provenance.

### Build natively on cupboard-dockers

Archive the committed Git tree (not the dirty working tree) into a native arm64
build. Use the existing temporary-cgroup method and remove its nested `buildkit`
cgroup afterward. Log in to Gitea through `--password-stdin`, publish the three
tags and inspect registry metadata before deployment.

Alternatives considered: build on shed-storage with emulation (no registered
arm64 emulator) or an uncapped Pi build (unnecessary contention). Only arm64 is
required for this release; the previous amd64 build remains compatibility evidence.

### Pre-pull one image, then call the Portainer API

Use Docker only to pull the fixed target after Gitea authentication. Do not use
Docker to create or replace the managed container. Fetch `GET /api/stacks/4` and
`GET /api/stacks/4/file`, validate their shapes and submit
`PUT /api/stacks/4?endpointId=2` with:

- `stackFileContent`: the complete proposed compose text;
- `Env`: the stack's existing environment, unchanged and not printed;
- `prune: false` and `pullImage: false`.

The helper defaults to a sanitized plan. Apply requires an explicit flag, the
expected stack/service names and the expected old image. It aborts if the target
service is absent, appears more than once or the old image differs. Compose
parsing uses a YAML parser available in the execution environment rather than an
ad-hoc line replacement; serialization is used only for comparison and update,
without logging content.

Alternatives considered: `pullImage: true` or Docker container replacement.
Rejected because the former can refresh every floating image in the stack and the
latter bypasses Portainer ownership.

### Secret handling and evidence

Run the API helper on the Pi with the existing root-only
`/root/.portainer-agent/api-key` read in-process. Use the verified HTTPS endpoint
`https://cupboard-dockers.flissinger.com:9443/api`. Print only sanitized status,
stack/service identifiers, image names and comparison counts. Store rollback
material in a new root-only scratch directory outside Git and record only image
IDs, release metadata and acceptance results in project documentation.

### Acceptance and rollback

Compare the stack's service image list before and after to prove only gpio2mqtt
changed. Verify container image ID/labels, process health and logs, offline module
checks, MQTT/mTLS connection and all three Home Assistant contact states. Repeat
the `/proc` CPU measurement rather than relying on Docker stats. Do not physically
actuate locks or force a door transition; if a normal transition occurs, verify it
without treating its absence as a failure.

On failure before the API update, stop without changing the stack. On failure
afterward, restore the saved stack file and original `Env` through the same API
with `prune: false` and `pullImage: false`, then repeat the critical checks.
Keep the previous Docker Hub tag and image ID locally throughout.

## Risks / Trade-offs

- Missing runtime compiler breaks future native runtime installs → Document the
  build-time lockfile requirement; current modules pass with networking disabled.
- Portainer payload loss could clear environment or alter services → Fetch both
  stack representations, require exact old-state guards and compare sanitized
  service/image and environment fingerprints before applying.
- Private registry authentication could fail during a later recreation → Verify
  the Pi can pull the fixed tag before applying and leave registry credentials in
  Docker's root-only credential store, never in compose or Git.
- Native build contention could affect cupboard services → Confine the build to
  one named CPU at one CPU and do not start a duplicate after a timeout.
- New batch polling could change initial event timing → Unit tests cover one
  snapshot and per-input behavior; acceptance compares all three initial states.
- Rollback could accidentally pull or prune → Reuse the same explicit false flags
  and retain the old image tag and ID.

## Migration Plan

1. Implement sanitized documentation and the Portainer helper; test its parser
   and plan/apply guards against new isolated fixtures.
2. Commit and push the documentation/OpenSpec baseline to GitHub and Gitea.
3. Build that commit natively, publish `v0.1.2` plus floating registry tags and
   inspect the arm64 manifest and OCI labels.
4. Capture the current stack and rollback material, pre-pull only `v0.1.2` and
   review the sanitized plan.
5. Apply the one-service API update, verify runtime and consumer behavior and
   record the observed image digest and checks.
6. Update OpenSpec tasks and deployment documentation, then push both remotes.
   Archive the change only after acceptance; otherwise roll back and record the
   blocker without claiming success.
