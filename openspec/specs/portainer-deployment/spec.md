# portainer-deployment Specification

## Purpose

Deploy only gpio2mqtt through the cupboard Portainer API while preserving all
other stack configuration and keeping a tested route back to the previous image.

## Requirements

### Requirement: Stack updates preserve existing configuration
The deployment SHALL read the current stack and environment, change only the
gpio2mqtt image reference and submit the complete environment with `prune: false`
and `pullImage: false`. Raw stack content and credentials SHALL NOT be logged or
committed.

#### Scenario: A deployment plan is generated
- **WHEN** the helper compares the current and proposed stack files
- **THEN** only the gpio2mqtt image line differs, the environment is unchanged and
  output is limited to sanitized identifiers and status

### Requirement: Other cupboard services are not refreshed
Only the fixed gpio2mqtt release image SHALL be pulled before the API update.
The deployment SHALL NOT request a stack-wide image pull or intentionally
recreate another service.

#### Scenario: The cupboard stack is updated
- **WHEN** the target image is present and the API update completes
- **THEN** every other service retains its previous image reference and container
  identity unless Portainer explicitly reports a dependency requiring otherwise

### Requirement: Deployment is verified at runtime and consumer level
Acceptance SHALL confirm the expected image and Git revision, a healthy running
container, an MQTT/mTLS connection, initial values for all three contacts and no
runtime dependency download or reconnect loop.

#### Scenario: The new container passes acceptance
- **WHEN** logs, container metadata, MQTT connectivity and the three Home
  Assistant contact entities are checked
- **THEN** the expected release runs, MQTT connects once, all initial contact
   values are present and no install or reconnect failure is observed

#### Scenario: Portainer responds before container replacement completes
- **WHEN** the update API returns while the old container is still visible
- **THEN** acceptance waits within a bounded deadline for the new container
  before checking its health and revision through container inspection

### Requirement: The previous deployment can be restored
The pre-update stack file and previous local image SHALL be retained for
rollback. Rollback SHALL restore the saved stack through the same API and SHALL
NOT pull images or prune other services.

#### Scenario: Acceptance fails after the update
- **WHEN** rollback is requested
- **THEN** the saved stack file is submitted with its original environment and
  flags, and gpio2mqtt again runs the snapshot's previous image from local storage

### Requirement: Deployment evidence is sanitized and reproducible
The project SHALL document the release tag, source revision, target stack and
endpoint, verification results and rollback procedure without storing raw stack
files, credentials or secret values.

#### Scenario: Another operator reviews the release
- **WHEN** the README, Docker notes and OpenSpec records are read
- **THEN** they provide enough structural information to reproduce, verify and
  roll back the deployment without exposing secrets
