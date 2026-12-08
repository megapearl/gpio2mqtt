"""Isolated tests for the gpio2mqtt Portainer deployment helper."""

import copy
import difflib
import io
import json
import os
import tempfile
import urllib.error
from pathlib import Path
from unittest.mock import patch

import pytest
import yaml

from deploy.portainer.gpio2mqtt_stack import (
    DeploymentError,
    StackClient,
    StackSnapshot,
    apply_backup,
    build_update_plan,
    create_backup,
    make_snapshot,
    rollback_backup,
    update_payload,
)

OLD_IMAGE = "megapearl/gpio2mqtt:latest"
TARGET_IMAGE = "shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2"
FIXTURE_VALUE = "fixture-value-not-a-secret"
COMPOSE = f"""version: '3.8'
services:
  autoheal:
    image: willfarrell/autoheal:1.2.0
  gpio2mqtt:
    image: \"{OLD_IMAGE}\"
    devices:
      - /dev/i2c-1
  emqx:
    image: emqx/emqx-enterprise:latest
"""


def fixture_snapshot():
    stack = {
        "Id": 4,
        "Name": "cupboard-dockers",
        "EndpointId": 2,
        "Env": [{"name": "FIXTURE", "value": FIXTURE_VALUE}],
        "UnprintedMetadata": {"keep": True},
    }
    return make_snapshot(
        stack,
        {"StackFileContent": COMPOSE},
        4,
        "cupboard-dockers",
    )


class FakeClient:
    def __init__(self, snapshot):
        self.current = snapshot
        self.stack_name = "cupboard-dockers"
        self.update_calls = []

    def snapshot(self, stack_id):
        assert stack_id == 4
        return copy.deepcopy(self.current)

    def update_stack(self, stack_id, endpoint_id, payload):
        self.update_calls.append((stack_id, endpoint_id, payload))


def test_plan_changes_exactly_one_image_scalar_and_preserves_env_and_flags():
    snapshot = fixture_snapshot()
    plan = build_update_plan(snapshot, "gpio2mqtt", OLD_IMAGE, TARGET_IMAGE)

    changed_lines = [
        line
        for line in difflib.unified_diff(
            snapshot.content.splitlines(), plan.content.splitlines()
        )
        if line.startswith(("+", "-")) and not line.startswith(("+++", "---"))
    ]
    assert changed_lines == [
        f'-    image: "{OLD_IMAGE}"',
        f"+    image: {TARGET_IMAGE}",
    ]
    assert plan.compose["services"]["autoheal"] == snapshot.compose["services"]["autoheal"]
    assert plan.compose["services"]["emqx"] == snapshot.compose["services"]["emqx"]
    assert plan.unchanged_service_count == 2

    payload = update_payload(plan.content, snapshot.env)
    assert payload["Env"] is snapshot.env
    assert payload["prune"] is False
    assert payload["pullImage"] is False
    assert yaml.safe_load(payload["stackFileContent"])["services"]["gpio2mqtt"]["image"] == TARGET_IMAGE


def test_plan_rejects_unexpected_old_image_without_changing_content():
    with pytest.raises(DeploymentError, match="Unexpected image") as error:
        build_update_plan(fixture_snapshot(), "gpio2mqtt", "wrong:image", TARGET_IMAGE)
    assert FIXTURE_VALUE not in str(error.value)


def test_plan_rejects_missing_service():
    with pytest.raises(DeploymentError, match="Service not found"):
        build_update_plan(fixture_snapshot(), "missing", OLD_IMAGE, TARGET_IMAGE)


def test_stack_shape_failure_is_sanitized():
    stack = copy.deepcopy(fixture_snapshot().stack)
    stack["Name"] = "unexpected"
    with pytest.raises(DeploymentError, match="Stack identity") as error:
        make_snapshot(stack, {"StackFileContent": COMPOSE}, 4, "cupboard-dockers")
    assert FIXTURE_VALUE not in str(error.value)


def test_backup_apply_and_permissions(tmp_path: Path):
    snapshot = fixture_snapshot()
    client = FakeClient(snapshot)
    backup = tmp_path / "nested" / "before.json"
    create_backup(client, 4, backup, "gpio2mqtt", OLD_IMAGE, TARGET_IMAGE)

    assert backup.stat().st_mode & 0o777 == 0o600
    with pytest.raises(DeploymentError, match="already exists"):
        create_backup(client, 4, backup, "gpio2mqtt", OLD_IMAGE, TARGET_IMAGE)

    apply_backup(client, backup, "cupboard-dockers")
    assert len(client.update_calls) == 1
    stack_id, endpoint_id, payload = client.update_calls[0]
    assert (stack_id, endpoint_id) == (4, 2)
    assert payload["Env"] == snapshot.env
    assert payload["prune"] is False
    assert payload["pullImage"] is False
    assert yaml.safe_load(payload["stackFileContent"])["services"]["gpio2mqtt"]["image"] == TARGET_IMAGE


def test_apply_aborts_on_environment_drift_without_secrets():
    snapshot = fixture_snapshot()
    client = FakeClient(snapshot)
    backup = Path(tempfile.mkdtemp(dir="/tmp/opencode")) / "before.json"
    create_backup(client, 4, backup, "gpio2mqtt", OLD_IMAGE, TARGET_IMAGE)
    client.current.env[0]["value"] = "changed-fixture-value"

    with pytest.raises(DeploymentError, match="drifted") as error:
        apply_backup(client, backup, "cupboard-dockers")
    assert "changed-fixture-value" not in str(error.value)
    assert client.update_calls == []


def test_rollback_restores_original_content_and_environment():
    original = fixture_snapshot()
    client = FakeClient(original)
    backup = Path(tempfile.mkdtemp(dir="/tmp/opencode")) / "before.json"
    plan = create_backup(client, 4, backup, "gpio2mqtt", OLD_IMAGE, TARGET_IMAGE)
    client.current = StackSnapshot(
        stack=copy.deepcopy(original.stack),
        content=plan.content,
        compose=plan.compose,
    )

    rollback_backup(client, backup, "cupboard-dockers")
    assert len(client.update_calls) == 1
    _, _, payload = client.update_calls[0]
    assert payload["stackFileContent"] == original.content
    assert payload["Env"] == original.env
    assert payload["prune"] is False
    assert payload["pullImage"] is False


def test_rollback_rejects_unexpected_live_image():
    original = fixture_snapshot()
    client = FakeClient(original)
    backup = Path(tempfile.mkdtemp(dir="/tmp/opencode")) / "before.json"
    create_backup(client, 4, backup, "gpio2mqtt", OLD_IMAGE, TARGET_IMAGE)

    with pytest.raises(DeploymentError, match="Refusing rollback"):
        rollback_backup(client, backup, "cupboard-dockers")
    assert client.update_calls == []


def test_http_error_never_includes_response_body():
    error = urllib.error.HTTPError(
        "https://fixture.invalid", 400, "bad", {}, io.BytesIO(b"body-must-not-leak")
    )
    client = StackClient("https://fixture.invalid", "fixture-key", "cupboard-dockers")
    with patch("urllib.request.urlopen", side_effect=error):
        with pytest.raises(DeploymentError) as caught:
            client._request("GET", "/stacks/4")
    assert "http=400" in str(caught.value)
    assert "body-must-not-leak" not in str(caught.value)


def test_fixtures_are_not_production_stack_data():
    document = json.dumps(fixture_snapshot().stack)
    assert "fixture-value-not-a-secret" in document
    assert "/root/.portainer-agent/api-key" not in document
    assert len(fixture_snapshot().compose["services"]) == 3
