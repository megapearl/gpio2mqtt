"""Regression tests for batched GPIO polling and stream direction flags."""

import asyncio
from typing import Any, Dict, Iterable, List, Optional, cast
from unittest.mock import AsyncMock, patch

import pytest

from mqtt_io.config import validate_and_normalise_main_config
from mqtt_io.events import StreamDataSubscribeEvent
from mqtt_io.modules.gpio import GenericGPIO, PinDirection, PinPUD
from mqtt_io.modules.gpio.mcp23017 import GPIO as MCP23017GPIO
from mqtt_io.modules.stream import GenericStream
from mqtt_io.server import MqttIo
from mqtt_io.types import ConfigType, PinType


class _FakeMcp23017Device:
    def __init__(self, gpio: int) -> None:
        self._gpio = gpio
        self.reads = 0

    @property
    def gpio(self) -> int:
        self.reads += 1
        return self._gpio


class _BatchGPIO(GenericGPIO):
    SUPPORTS_BATCHED_POLLING = True

    def __init__(self, values: Dict[PinType, bool]) -> None:
        self.values = values
        self.batch_reads = 0
        self.single_reads = 0
        super().__init__({"name": "mcp"})

    def setup_module(self) -> None:
        pass

    def setup_pin(
        self,
        pin: PinType,
        direction: PinDirection,
        pullup: PinPUD,
        pin_config: ConfigType,
        initial: Optional[str] = None,
    ) -> None:
        pass

    def set_pin(self, pin: PinType, value: bool) -> None:
        self.values[pin] = value

    def get_pin(self, pin: PinType) -> bool:
        self.single_reads += 1
        return self.values[pin]

    def get_pins(self, pins: Iterable[PinType]) -> Dict[PinType, bool]:
        self.batch_reads += 1
        return {pin: self.values[pin] for pin in pins}


class _Stream(GenericStream):
    def setup_module(self) -> None:
        pass

    def read(self) -> Optional[bytes]:
        return None

    def write(self, data: bytes) -> None:
        pass


def _close_server(mqttio: MqttIo, loop: asyncio.AbstractEventLoop) -> None:
    try:
        loop.run_until_complete(mqttio.shutdown())
    finally:
        for gpio_module in mqttio.gpio_modules.values():
            gpio_module.executor.shutdown(wait=False)
        for stream_module in mqttio.stream_modules.values():
            stream_module.executor.shutdown(wait=False)
        loop.close()


def _coroutine_name(task: "asyncio.Task[Any]") -> str:
    return str(cast(Any, task.get_coro()).__name__)


def test_mcp23017_reads_one_register_for_all_requested_pins() -> None:
    module = object.__new__(MCP23017GPIO)
    device = _FakeMcp23017Device((1 << 4) | (1 << 14))
    module.io = device

    assert module.get_pins([4, 6, 14]) == {4: True, 6: False, 14: True}
    assert device.reads == 1
    assert module.get_pin(6) is False
    assert device.reads == 2


def test_same_interval_inputs_share_one_batched_poller() -> None:
    config = validate_and_normalise_main_config(
        {
            "mqtt": {"host": "localhost"},
            "gpio_modules": [{"name": "mcp", "module": "mcp23017"}],
            "digital_inputs": [
                {"name": "backdoor", "module": "mcp", "pin": 4},
                {"name": "frontdoor", "module": "mcp", "pin": 6},
                {"name": "window", "module": "mcp", "pin": 14},
            ],
        }
    )
    loop = asyncio.new_event_loop()
    mqttio = MqttIo(config, loop=loop)
    module = _BatchGPIO({4: False, 6: True, 14: False})
    try:
        with patch("mqtt_io.server._init_module", return_value=module):
            mqttio._init_gpio_modules()
            mqttio._init_digital_inputs()
        assert len(mqttio.transient_tasks) == 1
        assert (
            _coroutine_name(mqttio.transient_tasks[0])
            == "digital_input_group_poller"
        )

        loop.run_until_complete(asyncio.sleep(0.02))
        assert module.batch_reads == 1
        assert module.single_reads == 0
    finally:
        _close_server(mqttio, loop)


@pytest.mark.parametrize(
    ("read", "write"),
    [(False, False), (False, True), (True, False), (True, True)],
)
def test_stream_direction_flags_control_tasks_queues_and_subscriptions(
    read: bool, write: bool
) -> None:
    config = validate_and_normalise_main_config(
        {
            "mqtt": {"host": "localhost", "topic_prefix": "test"},
            "stream_modules": [
                {"name": "alarm", "module": "serial", "read": read, "write": write}
            ],
        }
    )
    loop = asyncio.new_event_loop()
    mqttio = MqttIo(config, loop=loop)
    stream = _Stream({})
    subscribe = AsyncMock()
    setattr(mqttio, "_mqtt_subscribe", subscribe)
    try:
        with patch("mqtt_io.server._init_module", return_value=stream):
            mqttio._init_stream_modules()

        task_names: List[str] = [
            _coroutine_name(task) for task in mqttio.transient_tasks
        ]
        assert ("stream_poller" in task_names) is read
        assert ("stream_output_loop" in task_names) is write
        assert ("alarm" in mqttio.stream_output_queues) is write

        mqttio.event_bus.fire(StreamDataSubscribeEvent())
        for _ in range(3):
            loop.run_until_complete(asyncio.sleep(0))
        expected_topics = ["test/stream/alarm/send"] if write else []
        if write:
            subscribe.assert_called_once_with(expected_topics)
        else:
            subscribe.assert_not_called()
    finally:
        _close_server(mqttio, loop)
