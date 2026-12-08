#!/usr/bin/env python3
"""Deploy one newly built fixed gpio2mqtt image entirely through Portainer."""

import json
import os
import ssl
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Optional

from deploy.portainer.gpio2mqtt_stack import (
    DEFAULT_ENDPOINT_ID,
    DEFAULT_SERVICE,
    DEFAULT_STACK_ID,
    DEFAULT_STACK_NAME,
    DeploymentError,
    StackClient,
    _service_image,
    apply_backup,
    create_backup,
    rollback_backup,
)

CONTACTS = ("kitchen_backdoor", "hallway_frontdoor", "bathroom_window")


class ReleaseClient(StackClient):
    """Portainer/Docker API operations needed for release acceptance."""

    def _raw_request(self, method: str, path: str, timeout: int = 30) -> Any:
        request = urllib.request.Request(
            self.base_url + path,
            headers={"X-API-Key": self.api_key, "Accept": "application/json"},
            method=method,
        )
        try:
            return urllib.request.urlopen(
                request, timeout=timeout, context=ssl.create_default_context()
            )
        except urllib.error.HTTPError as exc:
            raise DeploymentError(
                f"Portainer request failed: method={method} path={path} http={exc.code}"
            ) from None
        except (urllib.error.URLError, TimeoutError) as exc:
            raise DeploymentError(
                f"Portainer request failed: method={method} path={path} error={type(exc).__name__}"
            ) from None

    def pull_image(self, endpoint_id: int, image: str) -> None:
        query = urllib.parse.urlencode({"fromImage": image})
        with self._raw_request(
            "POST", f"/endpoints/{endpoint_id}/docker/images/create?{query}", timeout=180
        ) as response:
            statuses = 0
            for raw_line in response:
                if not raw_line.strip():
                    continue
                try:
                    status = json.loads(raw_line)
                except json.JSONDecodeError:
                    raise DeploymentError("Image pull returned an invalid status stream") from None
                if "error" in status:
                    raise DeploymentError("Portainer reported an image pull error")
                statuses += 1
        if statuses == 0:
            raise DeploymentError("Image pull returned no status")

    def containers(self, endpoint_id: int) -> Any:
        return self._request("GET", f"/endpoints/{endpoint_id}/docker/containers/json?all=1")

    def container(self, endpoint_id: int, container_id: str) -> Any:
        return self._request("GET", f"/endpoints/{endpoint_id}/docker/containers/{container_id}/json")

    def logs(self, endpoint_id: int, container_id: str) -> str:
        with self._raw_request(
            "GET",
            f"/endpoints/{endpoint_id}/docker/containers/{container_id}/logs?stdout=true&stderr=true&tail=200",
        ) as response:
            payload = response.read()
        return payload.decode("utf-8", errors="replace")


def containers_by_name(client: ReleaseClient) -> Dict[str, Dict[str, str]]:
    containers = client.containers(DEFAULT_ENDPOINT_ID)
    if not isinstance(containers, list):
        raise DeploymentError("Invalid container list response")
    result: Dict[str, Dict[str, str]] = {}
    for container in containers:
        if not isinstance(container, dict) or not isinstance(container.get("Id"), str):
            raise DeploymentError("Invalid container entry in response")
        names = container.get("Names") or []
        if names:
            result[names[0].lstrip("/")] = {
                "id": container["Id"],
                "image": container.get("Image", ""),
            }
    return result


def assert_only_target_changed(
    before: Dict[str, Dict[str, str]], after: Dict[str, Dict[str, str]], service: str
) -> None:
    if set(before) != set(after):
        raise DeploymentError("The container set changed unexpectedly")
    for name in before:
        if name != service and before[name] != after[name]:
            raise DeploymentError(f"Unexpected container change: {name}")
    if service not in after or before[service]["id"] == after[service]["id"]:
        raise DeploymentError("The target container was not recreated")


def wait_healthy(client: ReleaseClient, container_id: str, image: str) -> Dict[str, Any]:
    for _ in range(18):
        container = client.container(DEFAULT_ENDPOINT_ID, container_id)
        state = container.get("State", {})
        if container.get("Config", {}).get("Image") != image:
            raise DeploymentError("Running container has an unexpected image reference")
        if state.get("Status") == "running" and state.get("Health", {}).get("Status") == "healthy":
            return container
        time.sleep(5)
    raise DeploymentError("Container did not become healthy within 90 seconds")


def wait_recreated(
    client: ReleaseClient, previous_id: str, image: str
) -> Dict[str, Dict[str, str]]:
    """Portainer can return before Compose has replaced the container."""
    for _ in range(36):
        after = containers_by_name(client)
        target = after.get(DEFAULT_SERVICE, {})
        if target.get("id") != previous_id and target.get("image") == image:
            return after
        time.sleep(5)
    raise DeploymentError("Target container was not recreated within 180 seconds")


def verify_runtime(
    client: ReleaseClient, container: Dict[str, Any], release_sha: str
) -> None:
    labels = container.get("Config", {}).get("Labels", {})
    revision = labels.get("org.opencontainers.image.revision")
    # v0.1.3 was published by the build wrapper with a seven-character revision.
    legacy_revision = (
        labels.get("org.opencontainers.image.version") == "v0.1.3"
        and revision == release_sha[:7]
    )
    if revision != release_sha and not legacy_revision:
        raise DeploymentError("Running image has an unexpected source revision")
    logs = client.logs(DEFAULT_ENDPOINT_ID, container["Id"])
    if "Connected to MQTT" not in logs:
        raise DeploymentError("No successful MQTT connection was logged")
    for contact in CONTACTS:
        if f"Digital input '{contact}' value changed" not in logs:
            raise DeploymentError(f"Missing initial input publication: {contact}")
    forbidden = (
        "Collecting ",
        "Downloading ",
        "Installing collected packages",
        "Connection to MQTT broker failed",
        "Exception in critical task",
    )
    if any(marker in logs for marker in forbidden):
        raise DeploymentError("Runtime dependency installation or an MQTT failure was logged")


def check_contacts() -> Dict[str, str]:
    base_url = os.environ["HASS_URL"].rstrip("/")
    token = os.environ["HASS_TOKEN"]
    states: Dict[str, str] = {}
    for contact in CONTACTS:
        request = urllib.request.Request(
            f"{base_url}/api/states/binary_sensor.{contact}",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=20) as response:
                data = json.load(response)
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise DeploymentError(f"Home Assistant contact check failed: {contact}") from None
        state = data.get("state")
        if state not in ("on", "off"):
            raise DeploymentError(f"Home Assistant contact is unavailable: {contact}")
        states[contact] = state
    return states


def deploy(
    image: str,
    release_sha: str,
    backup_path: Path,
    client: Optional[ReleaseClient] = None,
) -> None:
    if client is None:
        base_url = os.environ.get(
            "PORTAINER_BASE_URL", "https://cupboard-dockers.flissinger.com:9443/api"
        )
        client = ReleaseClient(
            base_url, os.environ["PORTAINER_API_KEY"], DEFAULT_STACK_NAME
        )
    before = containers_by_name(client)
    snapshot = client.snapshot(DEFAULT_STACK_ID)
    old_image = _service_image(snapshot.compose, DEFAULT_SERVICE)
    applied = False

    try:
        client.pull_image(DEFAULT_ENDPOINT_ID, image)
        print(f"PULL service={DEFAULT_SERVICE} image={image} status=ok")
        create_backup(client, DEFAULT_STACK_ID, backup_path, DEFAULT_SERVICE, old_image, image)
        print(f"PLAN service={DEFAULT_SERVICE} old={old_image} new={image} backup_ready=true")
        apply_backup(client, backup_path, DEFAULT_STACK_NAME)
        applied = True

        after = wait_recreated(client, before[DEFAULT_SERVICE]["id"], image)
        assert_only_target_changed(before, after, DEFAULT_SERVICE)
        container_id = after[DEFAULT_SERVICE]["id"]
        container = wait_healthy(client, container_id, image)
        verify_runtime(client, container, release_sha)
        states = check_contacts()
        print(
            f"DEPLOY_OK service={DEFAULT_SERVICE} image={image} "
            f"other_services_unchanged={len(before) - 1} contacts={json.dumps(states, sort_keys=True)}"
        )
    except Exception as exc:
        if not applied:
            raise
        try:
            current_id = containers_by_name(client)[DEFAULT_SERVICE]["id"]
            rollback_backup(client, backup_path, DEFAULT_STACK_NAME)
            restored = wait_recreated(client, current_id, old_image)
            restored_id = restored[DEFAULT_SERVICE]["id"]
            wait_healthy(client, restored_id, old_image)
        except Exception as rollback_exc:
            cause = str(exc) if isinstance(exc, DeploymentError) else type(exc).__name__
            rollback_cause = (
                str(rollback_exc) if isinstance(rollback_exc, DeploymentError)
                else type(rollback_exc).__name__
            )
            raise DeploymentError(
                f"Deployment failed ({cause}); rollback failed ({rollback_cause})"
            ) from None
        print(f"ROLLBACK_OK service={DEFAULT_SERVICE} image={old_image}")
        if isinstance(exc, DeploymentError):
            raise
        raise DeploymentError(f"Deployment failed: {type(exc).__name__}") from None


def main() -> int:
    if len(sys.argv) != 3:
        print("Usage: release_deploy.py IMAGE FULL_GIT_SHA", file=sys.stderr)
        return 2
    image, release_sha = sys.argv[1:]
    if ":" not in image.rsplit("/", 1)[-1]:
        print("Image must include a fixed version tag", file=sys.stderr)
        return 2
    version = image.rsplit(":", 1)[1]
    backup_path = Path(
        os.environ.get(
            "GPIO2MQTT_BACKUP_PATH", f"/root/.gpio2mqtt-release/{version}-before.json"
        )
    )
    try:
        deploy(image, release_sha, backup_path)
        return 0
    except DeploymentError as exc:
        print(f"DEPLOY_FAILED {exc}", file=sys.stderr)
        return 1
    except KeyError as exc:
        print(f"DEPLOY_FAILED missing environment entry: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
