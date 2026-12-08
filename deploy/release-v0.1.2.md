# Release evidence: gpio2mqtt v0.1.2

## Source and registry

| Item | Value |
|---|---|
| Source commit | `5fe1445e9ca3bd9551662ccaf2e371c95d0d5cb6` |
| Fixed image | `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2` |
| Additional tags | `latest`, `master` (not selected for deployment) |
| Registry manifest digest | `sha256:54286ccb54b3c6bce8da3c5f52285394960a115bc271356556b4cf8335a1caae` |
| Local image ID | `sha256:04fd5c3a6c1c31a4a65f210d41b63ff4c6c3ba2067f06f45287852458a62ef03` |
| Architecture | `linux/arm64` |
| Image size | 182,805,732 bytes |
| OCI version label | `v0.1.2` |
| OCI revision label | `5fe1445e9ca3bd9551662ccaf2e371c95d0d5cb6` |
| OCI source label | `https://github.com/megapearl/gpio2mqtt` |

The image was built from `git archive` of the exact source commit on
cupboard-dockers. Build instructions were confined to CPU 3 at one CPU. The
temporary cgroup was removed after the build.

## Validation before deployment

- Source suites: 17 Pytest tests and 27 Behave scenarios / 228 steps passed.
- Strict MyPy passed for 66 source files; Pylint scored 10/10.
- OpenSpec `deploy-optimized-gpio2mqtt-to-cupboard` passed strict validation.
- The fixed registry tag resolved to the digest above with the expected arm64
  image ID, size and OCI labels.
- `pip check`: no broken requirements.
- With `--network none`: mqtt-io 2.7.0 imported, MCP23017 and serial requirement
  checks were satisfied, aiomqtt 2.5.1, pyserial 3.5 and PyYAML 6.0.3 were used.
- GCC was absent. `/config.yml`, `/.env` and `/home/mqtt_io/.env` were absent.
- No production stack file, environment values or credentials are included in
  this evidence.

## Deployment acceptance

The Portainer 3.1.0 API update succeeded on 2026-12-08 for stack 4 on endpoint 2
with the original five environment entries, `prune: false` and
`pullImage: false`. Only the gpio2mqtt image scalar changed; the other nine stack
service image references and every non-gpio2mqtt container ID remained unchanged.

- Running container ID:
  `4024ba013fded09f0346f171994d7bcd7c279ffff548f5b9c98b2e5499cf5e21`.
- The container uses image ID `04fd5c3a…` and the expected fixed tag, version
  label and full source revision. Its healthcheck is `healthy` with exit code 0.
- MQTT connected once over the existing unchanged mTLS configuration. No
  dependency downloads, MQTT connection failures or critical-task exceptions
  were observed.
- All three inputs published their initial values. Home Assistant reports
  `kitchen_backdoor`, `hallway_frontdoor` and `bathroom_window` as `off`, matching
  the pre-deployment baseline. No door or lock was actuated.
- A ten-second `/proc` sample measured 2.5% CPU (1.6% main thread and 0.9% one
  active GPIO worker), down from the 6.1% pre-deployment sample. Docker stats was
  not used for this comparison.
- The previous `megapearl/gpio2mqtt:latest` image remains available as image ID
  `593ac962…`. The mode-0600 rollback snapshot is retained at
  `/root/.gpio2mqtt-release/v0.1.2-before.json`. The helper and its minimal
  PyYAML venv are retained beside it so rollback does not depend on `/tmp`.
  The API rollback command is documented in `DOCKER.md`; it was not executed
  because acceptance passed.
- No raw logs, environment values or secrets are included in this evidence.
