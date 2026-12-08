# gpio2mqtt v0.1.4 automated release evidence

Observed on 2026-12-08. The complete existing build wrapper finished successfully,
including its automatic Portainer deployment hook.

## Release identity

- Source/tag: `v0.1.4`, `b6be8f58eeacfeb2df637383a7ec927ec69280b4`.
- Build/deploy scripts: `901dadb` in `donald/scripts`.
- Production image: `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.4`.
- Index: `sha256:88b5410deb32df40680a7b344c6d2e53ee9dd9c649a372d79222ebb8ce8c8569`.
- Platforms: `linux/amd64` and `linux/arm64`.
- Gitea and GHCR fixed tag, `latest` and `master` all matched the index.
- Git tags and releases published to both Gitea and GitHub.
- Pi image ID: `sha256:1ee928b1a333912a613c5b2e30eb8dc598f1d307c2e90ae3012cbb6836b700eb`.
- OCI revision matches the complete source SHA above.

## Validation

Command on shed-storage:

```bash
sudo -n bash /mnt/storage/projects/scripts/build-gpio2mqtt-custom-docker.sh \
  --force --tag=v0.1.4 --target=both
```

- Nineteen deployment fixture tests passed, including asynchronous replacement,
  failed-health rollback and version/revision mismatch rejection.
- Shell syntax and changed-file whitespace checks passed.
- Release image `pip check` and offline MCP23017/serial requirements passed.
- Portainer 3.1.0, stack 4, endpoint 2: only gpio2mqtt changed from v0.1.3 to v0.1.4.
- The hook waited for replacement and healthy status, verified MQTT connection,
  all initial contact publications and no runtime installation/failure markers.
- `kitchen_backdoor`, `hallway_frontdoor`, `bathroom_window`: all available, `off`.
- Ten other container identities and image references unchanged.
- Hook reported `DEPLOY_OK`; independent subsequent inspection confirmed the
  fixed image, full revision and healthy state.

## Rollback

The pre-update snapshot is retained on **shed-storage** at
`/root/.gpio2mqtt-release/v0.1.4-before.json` (root-owned, mode 0600; directory
mode 0700). It restores v0.1.3. See [DOCKER.md](../DOCKER.md) for the root-helper
command with environment-based API credentials.

The v0.1.3 snapshot restoring v0.1.2 and the original Pi-side rollback material
remain intact. No rollback was needed for v0.1.4. Automatic failure rollback is
fixture-tested; a deliberate production failure was not injected.

For the preceding recovery and its root causes, see
[release-v0.1.3.md](release-v0.1.3.md).
