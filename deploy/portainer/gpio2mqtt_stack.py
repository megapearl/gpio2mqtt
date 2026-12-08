#!/usr/bin/env python3
"""Safely plan, apply or roll back one gpio2mqtt Portainer stack image."""

import argparse
import copy
import json
import os
import ssl
import sys
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import yaml
from yaml.nodes import MappingNode, Node, ScalarNode

DEFAULT_BASE_URL = "https://cupboard-dockers.flissinger.com:9443/api"
DEFAULT_API_KEY_FILE = "/root/.portainer-agent/api-key"
DEFAULT_STACK_ID = 4
DEFAULT_ENDPOINT_ID = 2
DEFAULT_STACK_NAME = "cupboard-dockers"
DEFAULT_SERVICE = "gpio2mqtt"
DEFAULT_OLD_IMAGE = "megapearl/gpio2mqtt:latest"
DEFAULT_TARGET_IMAGE = "shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2"


class DeploymentError(Exception):
    """A sanitized, expected deployment failure."""


@dataclass(frozen=True)
class StackSnapshot:
    stack: Dict[str, Any]
    content: str
    compose: Dict[str, Any]

    @property
    def env(self) -> List[Dict[str, Any]]:
        return self.stack["Env"]


@dataclass(frozen=True)
class UpdatePlan:
    content: str
    compose: Dict[str, Any]
    service: str
    old_image: str
    target_image: str
    unchanged_service_count: int


class StackClient:
    """Small Portainer API client that never logs secrets or response bodies."""

    def __init__(self, base_url: str, api_key: str, stack_name: str) -> None:
        if not api_key:
            raise DeploymentError("Portainer API key is empty")
        self.base_url = base_url.rstrip("/")
        self.api_key = api_key
        self.stack_name = stack_name

    def _request(self, method: str, path: str, payload: Optional[Dict[str, Any]] = None) -> Any:
        data = None
        headers = {"X-API-Key": self.api_key, "Accept": "application/json"}
        if payload is not None:
            data = json.dumps(payload).encode("utf-8")
            headers["Content-Type"] = "application/json"
        request = urllib.request.Request(
            self.base_url + path, data=data, headers=headers, method=method
        )
        try:
            with urllib.request.urlopen(
                request, timeout=30, context=ssl.create_default_context()
            ) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            raise DeploymentError(
                f"Portainer request failed: method={method} path={path} http={exc.code}"
            ) from None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise DeploymentError(
                f"Portainer request failed: method={method} path={path} error={type(exc).__name__}"
            ) from None

    def snapshot(self, stack_id: int) -> StackSnapshot:
        stack = self._request("GET", f"/stacks/{stack_id}")
        stack_file = self._request("GET", f"/stacks/{stack_id}/file")
        return make_snapshot(stack, stack_file, stack_id, self.stack_name)

    def update_stack(
        self, stack_id: int, endpoint_id: int, payload: Dict[str, Any]
    ) -> None:
        self._request("PUT", f"/stacks/{stack_id}?endpointId={endpoint_id}", payload)


def _require_dict(value: Any, label: str) -> Dict[str, Any]:
    if not isinstance(value, dict):
        raise DeploymentError(f"Invalid {label}: expected an object")
    return value


def _mapping_value(node: Node, key: str, label: str) -> Node:
    if not isinstance(node, MappingNode):
        raise DeploymentError(f"Invalid compose structure at {label}")
    for key_node, value_node in node.value:
        if isinstance(key_node, ScalarNode) and key_node.value == key:
            return value_node
    raise DeploymentError(f"Missing compose key at {label}")


def _service_image(compose: Dict[str, Any], service: str) -> str:
    services = compose.get("services")
    if not isinstance(services, dict) or service not in services:
        raise DeploymentError(f"Service not found: {service}")
    service_config = services[service]
    if not isinstance(service_config, dict):
        raise DeploymentError(f"Invalid service configuration: {service}")
    image = service_config.get("image")
    if not isinstance(image, str) or not image:
        raise DeploymentError(f"Service has no valid image: {service}")
    return image


def make_snapshot(
    stack: Any, stack_file: Any, expected_stack_id: int, expected_stack_name: str
) -> StackSnapshot:
    stack = _require_dict(stack, "stack response")
    stack_file = _require_dict(stack_file, "stack file response")
    if stack.get("Id") != expected_stack_id or stack.get("Name") != expected_stack_name:
        raise DeploymentError("Stack identity does not match the requested target")
    if not isinstance(stack.get("Env"), list):
        raise DeploymentError("Invalid stack environment: expected a list")
    content = stack_file.get("StackFileContent")
    if not isinstance(content, str) or not content:
        raise DeploymentError("Invalid stack file: StackFileContent is missing")
    compose = yaml.safe_load(content)
    compose = _require_dict(compose, "compose document")
    if not isinstance(compose.get("services"), dict):
        raise DeploymentError("Invalid compose document: services is missing")
    return StackSnapshot(stack=stack, content=content, compose=compose)


def build_update_plan(
    snapshot: StackSnapshot, service: str, expected_old_image: str, target_image: str
) -> UpdatePlan:
    old_image = _service_image(snapshot.compose, service)
    if old_image != expected_old_image:
        raise DeploymentError(
            f"Unexpected image for {service}: expected {expected_old_image}, found {old_image}"
        )
    if old_image == target_image:
        raise DeploymentError(f"Service {service} already uses {target_image}")
    if not target_image or any(character.isspace() for character in target_image):
        raise DeploymentError("Target image is not a valid single image reference")

    root = yaml.compose(snapshot.content)
    services_node = _mapping_value(root, "services", "services")
    service_node = _mapping_value(services_node, service, f"services.{service}")
    image_node = _mapping_value(service_node, "image", f"services.{service}.image")
    if not isinstance(image_node, ScalarNode) or image_node.value != old_image:
        raise DeploymentError(f"Unable to locate the exact image scalar for {service}")

    start = image_node.start_mark.index
    end = image_node.end_mark.index
    proposed_content = snapshot.content[:start] + target_image + snapshot.content[end:]
    proposed_compose = yaml.safe_load(proposed_content)
    proposed_compose = _require_dict(proposed_compose, "updated compose document")
    if _service_image(proposed_compose, service) != target_image:
        raise DeploymentError("Updated image did not parse back to the requested value")

    restored = copy.deepcopy(proposed_compose)
    restored["services"][service]["image"] = old_image
    if restored != snapshot.compose:
        raise DeploymentError("More than the target service image changed")
    if snapshot.content == proposed_content:
        raise DeploymentError("The proposed stack file is unchanged")

    return UpdatePlan(
        content=proposed_content,
        compose=proposed_compose,
        service=service,
        old_image=old_image,
        target_image=target_image,
        unchanged_service_count=len(snapshot.compose["services"]) - 1,
    )


def update_payload(content: str, env: List[Dict[str, Any]]) -> Dict[str, Any]:
    return {
        "stackFileContent": content,
        "Env": env,
        "prune": False,
        "pullImage": False,
    }


def _backup_document(snapshot: StackSnapshot, plan: UpdatePlan, stack_id: int) -> Dict[str, Any]:
    return {
        "format": 1,
        "stackId": stack_id,
        "stack": snapshot.stack,
        "stackFileContent": snapshot.content,
        "deployment": {
            "service": plan.service,
            "expectedOldImage": plan.old_image,
            "targetImage": plan.target_image,
        },
    }


def _read_backup(path: Path, expected_stack_name: str) -> Tuple[StackSnapshot, Dict[str, Any]]:
    try:
        with path.open(encoding="utf-8") as backup_file:
            document = json.load(backup_file)
    except (OSError, json.JSONDecodeError) as exc:
        raise DeploymentError(f"Unable to read rollback snapshot: {type(exc).__name__}") from None
    document = _require_dict(document, "rollback snapshot")
    if document.get("format") != 1 or not isinstance(document.get("stackId"), int):
        raise DeploymentError("Unsupported rollback snapshot format")
    snapshot = make_snapshot(
        document.get("stack"),
        {"StackFileContent": document.get("stackFileContent")},
        document["stackId"],
        expected_stack_name,
    )
    deployment = _require_dict(document.get("deployment"), "deployment metadata")
    for key in ("service", "expectedOldImage", "targetImage"):
        if not isinstance(deployment.get(key), str) or not deployment[key]:
            raise DeploymentError(f"Invalid deployment metadata: {key}")
    return snapshot, deployment


def create_backup(
    client: StackClient,
    stack_id: int,
    backup_path: Path,
    service: str,
    expected_old_image: str,
    target_image: str,
) -> UpdatePlan:
    try:
        backup_exists = backup_path.exists()
    except OSError:
        raise DeploymentError("Unable to access the rollback snapshot location") from None
    if backup_exists:
        raise DeploymentError(f"Rollback snapshot already exists: {backup_path}")
    snapshot = client.snapshot(stack_id)
    plan = build_update_plan(snapshot, service, expected_old_image, target_image)
    document = _backup_document(snapshot, plan, stack_id)
    backup_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        descriptor = os.open(
            backup_path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600
        )
        with os.fdopen(descriptor, "w", encoding="utf-8") as backup_file:
            json.dump(document, backup_file, sort_keys=True)
            backup_file.write("\n")
    except OSError as exc:
        raise DeploymentError(f"Unable to write rollback snapshot: {type(exc).__name__}") from None
    return plan


def _assert_unchanged(current: StackSnapshot, saved: StackSnapshot) -> None:
    if current.content != saved.content or current.env != saved.env:
        raise DeploymentError("Live stack or environment has drifted since the plan")


def apply_backup(client: StackClient, backup_path: Path, stack_name: str) -> UpdatePlan:
    saved, deployment = _read_backup(backup_path, stack_name)
    stack_id = saved.stack["Id"]
    current = client.snapshot(stack_id)
    _assert_unchanged(current, saved)
    plan = build_update_plan(
        current,
        deployment["service"],
        deployment["expectedOldImage"],
        deployment["targetImage"],
    )
    client.update_stack(
        stack_id,
        saved.stack["EndpointId"],
        update_payload(plan.content, current.env),
    )
    return plan


def rollback_backup(client: StackClient, backup_path: Path, stack_name: str) -> None:
    saved, deployment = _read_backup(backup_path, stack_name)
    stack_id = saved.stack["Id"]
    current = client.snapshot(stack_id)
    current_image = _service_image(current.compose, deployment["service"])
    if current_image != deployment["targetImage"]:
        raise DeploymentError(
            "Refusing rollback because the live service is not on the planned release"
        )
    client.update_stack(
        stack_id,
        saved.stack["EndpointId"],
        update_payload(saved.content, saved.env),
    )


def _read_api_key(path: str) -> str:
    if os.environ.get("PORTAINER_API_KEY"):
        return os.environ["PORTAINER_API_KEY"]
    try:
        with open(path, encoding="utf-8") as key_file:
            return key_file.read().strip()
    except OSError as exc:
        raise DeploymentError(f"Unable to read API key file: {type(exc).__name__}") from None


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--api-key-file", default=DEFAULT_API_KEY_FILE)
    parser.add_argument("--stack-id", type=int, default=DEFAULT_STACK_ID)
    parser.add_argument("--stack-name", default=DEFAULT_STACK_NAME)
    parser.add_argument("--service", default=DEFAULT_SERVICE)
    parser.add_argument("--expected-old-image", default=DEFAULT_OLD_IMAGE)
    parser.add_argument("--target-image", default=DEFAULT_TARGET_IMAGE)
    subparsers = parser.add_subparsers(dest="command", required=True)
    for command in ("plan", "apply", "rollback"):
        subparser = subparsers.add_parser(command)
        subparser.add_argument("--backup", type=Path, required=True)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = _parser().parse_args(argv)
    try:
        client = StackClient(args.base_url, _read_api_key(args.api_key_file), args.stack_name)
        if args.command == "plan":
            plan = create_backup(
                client,
                args.stack_id,
                args.backup,
                args.service,
                args.expected_old_image,
                args.target_image,
            )
            print(
                f"PLAN stack={args.stack_name} service={plan.service} "
                f"old={plan.old_image} new={plan.target_image} "
                f"other_services_unchanged={plan.unchanged_service_count} "
                "env_unchanged=true prune=false pullImage=false"
            )
        elif args.command == "apply":
            plan = apply_backup(client, args.backup, args.stack_name)
            print(f"APPLY stack={args.stack_name} service={plan.service} new={plan.target_image}")
        else:
            rollback_backup(client, args.backup, args.stack_name)
            print(f"ROLLBACK stack={args.stack_name} service={args.service} restored=true")
        return 0
    except DeploymentError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
