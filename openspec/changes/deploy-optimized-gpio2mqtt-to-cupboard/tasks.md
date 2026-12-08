# Tasks

## 1. Completed Source and Image Baseline

- [x] 1.1 Synchronize the running upstream 2.7.0 baseline in commit `c24202f` and verify both remotes contain it without restoring upstream publication workflows.
- [x] 1.2 Implement the fork-owned Docker, MCP23017, executor and stream-direction changes in commit `bd12cc8`; verify 7 Pytest tests, 27 Behave scenarios, strict MyPy and Pylint 10/10 pass.
- [x] 1.3 Build local amd64 and native arm64 test images; verify `pip check`, offline MCP23017/serial checks, OCI labels and no GCC, and record the 182,805,732-byte arm64 result without changing production.

## 2. Fork Documentation and Deployment Tooling

- [x] 2.1 Extend `README.md` and `README.md.j2` with the upstream/fork relationship, fork-owned differences, both Git remotes, OpenSpec entry point and fixed Gitea release image; verify the generated and source README sections agree.
- [x] 2.2 Update `DOCKER.md` and `CHANGELOG.md` with `v0.1.2`, the native arm64 build/publish route, runtime native-module compatibility, Portainer 3.1.0 target and sanitized rollback procedure; verify commands and identifiers match `design.md`.
- [x] 2.3 Add a secret-safe Portainer helper and isolated fixture tests for stack-shape validation, exact old-image guards, one-service compose changes, unchanged `Env`, `prune: false`, `pullImage: false` and rollback; verify no fixture or output contains production stack data or credentials.
- [x] 2.4 Run the new helper tests, existing Python suites and `openspec validate --strict`; verify all pass and only intended OpenSpec, documentation and deployment files are staged.

## 3. Source Release and Gitea Image Publication

- [x] 3.1 Commit the documentation, OpenSpec and helper baseline, push `master` to Gitea and GitHub, and verify both remote SHAs equal the release source commit.
- [x] 3.2 Archive that commit into a CPU-confined native arm64 build, publish `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2` plus `latest` and `master`, and verify the manifest, `v0.1.2` label and exact `GIT_SHA` label.
- [x] 3.3 Run offline module checks and `pip check` on the published arm64 image and record its digest and size in sanitized release evidence; verify no runtime compiler or production configuration is present.

## 4. Portainer Deployment and Acceptance

- [x] 4.1 Capture stack 4 and its file plus rollback material on the Pi, pre-pull only the fixed `v0.1.2` image and generate a sanitized plan; verify only gpio2mqtt changes and `Env` is unchanged.
- [x] 4.2 Apply the update through `PUT /api/stacks/4?endpointId=2` with `prune: false` and `pullImage: false`; verify the API succeeds and every other service retains its previous image reference and container identity.
- [x] 4.3 Verify container health, expected image/revision, MQTT/mTLS connection, all three Home Assistant contact states, no dependency downloads or reconnect loop, and a repeat `/proc` CPU sample; document results without raw logs or secrets.
- [x] 4.4 Retain the previous image and saved stack for rollback, document the API rollback command and execute it only if acceptance fails; verify either continued availability of the old local image or successful restoration and repeat critical checks after any rollback.

## 5. Delivery

- [ ] 5.1 Update the OpenSpec checklist and deployment documentation with the actual release digest and acceptance results, then commit and push both remotes and verify their SHAs match.
- [ ] 5.2 Run final OpenSpec and repository checks, verify the working tree is clean and production still runs `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2`, and archive the change only after all acceptance criteria pass.
