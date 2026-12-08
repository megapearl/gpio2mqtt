# gpio2mqtt v0.1.3 recovery evidence

Observed on 2026-12-08 through the cupboard Portainer API.

- Image: `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.3`.
- Source: `6f7d2cef239ec176904b84f406f00264c39a93f8`; the published OCI
  revision is the legacy seven-character `6f7d2ce`.
- Multiarch index:
  `sha256:ab84fbf223ec28b046d76ce1a7ed9e9e2ebdca576eeb734570a61228af8a1193`.
- Both `linux/amd64` and `linux/arm64` published to Gitea and GHCR;
  `v0.1.3`, `latest` and `master` matched that digest in both registries.
- Pi image ID:
  `sha256:e6a959a48ae270448b7994538cea304cfd108948b9ccb68c6d2849f1e152099e`.

The initial hook failed before stack mutation because the image's `mqtt_io`
user could not access the root-only backup directory. After correcting that
identity, Portainer accepted the update but returned before container recreation.
The helper checked too early and its premature rollback was refused because the
stack file had not yet switched. The update subsequently completed normally.

Independent acceptance confirmed a healthy running container, the expected
revision, MQTT connection and all three initial contact publications, without
runtime dependency downloads. All three HA contacts were available (`off`).
Every other container's creation timestamp predates this deployment.

The build-host snapshot `/root/.gpio2mqtt-release/v0.1.3-before.json` retains
the preceding v0.1.2 stack. This was a recovered release, not a clean end-to-end
hook success. Fixes include bounded asynchronous recreation waits, root-only
helper access, container-label inspection, full-SHA future builds and working
environment-based rollback credentials.
