# reproducible-container-images Specification

## Purpose

Provide a small, traceable gpio2mqtt image whose application and hardware
requirements can start offline and whose deployed registry tag maps to one
reviewed source revision.

## Requirements

### Requirement: Runtime requirements are locked and available offline
Application, transitive and hardware dependencies SHALL be pinned in one Docker
lockfile and installed together. The MCP23017 and serial module paths SHALL pass
their requirement checks with networking unavailable.

#### Scenario: The container starts without registry or package-network access
- **WHEN** the validated image runs its offline module checks with `--network none`
- **THEN** MCP23017 and serial dependencies are satisfied and `pip check` reports
  no broken requirements

### Requirement: Build tools stay out of the runtime image
Native extensions SHALL be compiled in a builder stage. The runtime image SHALL
contain the application and its virtual environment without GCC, build headers,
Poetry or APT metadata.

#### Scenario: The runtime filesystem is inspected
- **WHEN** the release image is checked
- **THEN** `gcc` is absent and native RPi.GPIO and support packages import on the
  target architecture

### Requirement: Releases are traceable and immutable in deployment
Every release SHALL carry OCI source, version and Git-revision labels and be
published to the internal Gitea registry with a fixed tag. Floating tags MAY
coexist, but Portainer SHALL use the fixed release tag.

#### Scenario: The v0.1.2 release is inspected
- **WHEN** registry metadata and the running image are read
- **THEN** `shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2` resolves to arm64
  content whose revision identifies the source commit used for the build

### Requirement: Local secrets and configuration stay out of build artifacts
Git metadata, `.env`, local production configuration, agent state and caches
SHALL be excluded from the Docker build context and no stack file or credential
SHALL be committed to Git.

#### Scenario: Repository and image contents are reviewed
- **WHEN** the release context and Git changes are inspected
- **THEN** no local secret, credential-bearing stack file or production config is
  present

### Requirement: Source and image checks precede release
A release SHALL pass the Python unit, behavior, type and lint suites and shall be
built and smoke-tested for every architecture used by its deployment.

#### Scenario: The cupboard release is accepted for publication
- **WHEN** the release candidate is built
- **THEN** the documented Python checks pass and the arm64 image passes offline
  import, dependency, metadata and compiler-absence checks
