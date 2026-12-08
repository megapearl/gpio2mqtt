"""Fixture tests for the fully API-driven gpio2mqtt release deployment."""

import copy
import json
from unittest.mock import patch

import pytest

from deploy.portainer.gpio2mqtt_stack import make_snapshot
from deploy.portainer.release_deploy import (
    ReleaseClient,
    assert_only_target_changed,
    deploy,
    verify_runtime,
    wait_recreated,
)

OLD_IMAGE = "shed-git.flissinger.com/donald/gpio2mqtt:v0.1.2"
NEW_IMAGE = "shed-git.flissinger.com/donald/gpio2mqtt:v0.1.3"
SHA = "0123456789abcdef0123456789abcdef01234567"
COMPOSE = f"""services:
  gpio2mqtt:
    image: {OLD_IMAGE}
  emqx:
    image: emqx/emqx-enterprise:latest
"""


def snapshot():
    return make_snapshot(
        {"Id": 4, "Name": "cupboard-dockers", "EndpointId": 2, "Env": []},
        {"StackFileContent": COMPOSE},
        4,
        "cupboard-dockers",
    )


class FakeReleaseClient:
    def __init__(self, target_health="healthy"):
        self.stack_name = "cupboard-dockers"
        self.current_image = OLD_IMAGE
        self.target_health = target_health
        self.update_calls = []
        self.pulls = []

    def snapshot(self, stack_id):
        current = snapshot()
        content = current.content.replace(OLD_IMAGE, self.current_image)
        compose = current.compose
        compose["services"]["gpio2mqtt"]["image"] = self.current_image
        return type(current)(stack=current.stack, content=content, compose=compose)

    def update_stack(self, stack_id, endpoint_id, payload):
        self.update_calls.append((stack_id, endpoint_id, payload))
        self.current_image = payload["stackFileContent"].split("image: ", 1)[1].splitlines()[0]

    def pull_image(self, endpoint_id, image):
        self.pulls.append(image)

    def containers(self, endpoint_id):
        if self.current_image == OLD_IMAGE:
            container_id = "old-container"
        else:
            container_id = "new-container"
        return [
            {"Id": container_id, "Names": ["/gpio2mqtt"], "Image": self.current_image},
            {"Id": "emqx-container", "Names": ["/emqx"], "Image": "emqx/emqx-enterprise:latest"},
        ]

    def container(self, endpoint_id, container_id):
        healthy = self.current_image == OLD_IMAGE or self.target_health == "healthy"
        return {
            "Id": container_id,
            "Config": {"Image": self.current_image, "Labels": {"org.opencontainers.image.revision": SHA}},
            "State": {
                "Status": "running",
                "Health": {"Status": "healthy" if healthy else "unhealthy"},
            },
        }

    def logs(self, endpoint_id, container_id):
        lines = ["Connected to MQTT"]
        lines.extend(
            f"Digital input '{name}' value changed to False"
            for name in ("kitchen_backdoor", "hallway_frontdoor", "bathroom_window")
        )
        return "\n".join(lines)


def test_only_target_container_may_change():
    before = {
        "gpio2mqtt": {"id": "old", "image": OLD_IMAGE},
        "emqx": {"id": "same", "image": "emqx"},
    }
    after = {
        "gpio2mqtt": {"id": "new", "image": NEW_IMAGE},
        "emqx": {"id": "same", "image": "emqx"},
    }
    assert_only_target_changed(before, after, "gpio2mqtt")
    after["emqx"]["id"] = "unexpected"
    with pytest.raises(Exception, match="Unexpected container change"):
        assert_only_target_changed(before, after, "gpio2mqtt")


@pytest.mark.parametrize("version,revision,accepted", [
    ("v0.1.3", SHA[:7], True),
    ("v0.1.4", SHA[:7], False),
    ("v0.1.3", "badbeef", False),
    ("v0.1.4", SHA, True),
])
def test_revision_labels(version, revision, accepted):
    client = FakeReleaseClient()
    container = client.container(2, "fixture")
    container["Config"]["Labels"] = {
        "org.opencontainers.image.version": version,
        "org.opencontainers.image.revision": revision,
    }
    if accepted:
        verify_runtime(client, container, SHA)
    else:
        with pytest.raises(Exception, match="unexpected source revision"):
            verify_runtime(client, container, SHA)


def test_successful_release_uses_one_targeted_pull_and_update(tmp_path):
    client = FakeReleaseClient()
    with patch("deploy.portainer.release_deploy.check_contacts", return_value={"kitchen_backdoor": "off"}):
        deploy(NEW_IMAGE, SHA, tmp_path / "before.json", client=client)
    assert client.pulls == [NEW_IMAGE]
    assert len(client.update_calls) == 1
    assert client.current_image == NEW_IMAGE


def test_failed_healthcheck_rolls_back_and_restores_old_image(tmp_path):
    client = FakeReleaseClient(target_health="unhealthy")
    with patch("deploy.portainer.release_deploy.time.sleep", return_value=None):
        with patch("deploy.portainer.release_deploy.check_contacts", return_value={}):
            with pytest.raises(Exception, match="did not become healthy"):
                deploy(NEW_IMAGE, SHA, tmp_path / "before.json", client=client)
    assert len(client.update_calls) == 2
    assert client.update_calls[-1][2]["stackFileContent"] == COMPOSE
    assert client.current_image == OLD_IMAGE


def test_recreation_waits_for_async_portainer_update():
    client = FakeReleaseClient()
    before = client.containers(2)
    client.current_image = NEW_IMAGE
    after = client.containers(2)
    with patch.object(client, "containers", side_effect=[before, [], after]):
        with patch("deploy.portainer.release_deploy.time.sleep") as sleep:
            result = wait_recreated(client, "old-container", NEW_IMAGE)
    assert result["gpio2mqtt"]["id"] == "new-container"
    assert sleep.call_count == 2


def test_pull_error_does_not_include_registry_error_body():
    class Response:
        def __enter__(self):
            return self

        def __exit__(self, *args):
            return None

        def __iter__(self):
            return iter([json.dumps({"error": "private-registry-error"}).encode()])

    client = ReleaseClient("https://fixture.invalid", "fixture-key", "cupboard-dockers")
    with patch("urllib.request.urlopen", return_value=Response()):
        with pytest.raises(Exception, match="pull error") as error:
            client.pull_image(2, NEW_IMAGE)
    assert "private-registry-error" not in str(error.value)
