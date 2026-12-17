import importlib.util
from pathlib import Path
from types import SimpleNamespace

import pytest

from framework.session import DeviceSession


class FakeDevice:
    def __init__(self):
        self.calls = []
        self.fail_init = False
        self.fail_drain = False
        self.frames = []

    def open(self):
        self.calls.append("open")

    def init_lin(self, channel, bitrate, *, master):
        self.calls.append("init")
        if self.fail_init:
            raise RuntimeError("initialization failed")

    def close(self):
        self.calls.append("close")

    def receive_lin(self, channel, max_frames):
        self.calls.append("drain")
        if self.fail_drain:
            raise RuntimeError("disconnected")
        frames, self.frames = self.frames[:max_frames], self.frames[max_frames:]
        return frames

    def lin_uds_request(self, channel, payload, *, timeout_ms):
        self.calls.append("request")
        return b"\x62\xf1\x00SN"

    def init_can(self, channel, bitrate, termination):
        self.calls.append("can_init")

    def start_receive(self, channel):
        self.calls.append("can_start")

    def clear_can(self, channel):
        self.calls.append("can_clear")


def test_connection_reused_and_closed():
    device = FakeDevice()
    session = DeviceSession(device)
    session.connect()
    session.connect()
    device.frames = [1, 2]
    session.drain_lin()
    assert session.read_sn(1000) == b"\x62\xf1\x00SN"
    session.drain_lin()
    session.close()
    assert device.calls == ["open", "init", "drain", "request", "drain", "close"]


def test_partial_initialization_is_closed():
    device = FakeDevice()
    device.fail_init = True
    session = DeviceSession(device)
    with pytest.raises(RuntimeError, match="initialization failed"):
        session.connect()
    assert device.calls == ["open", "init", "close"]


def test_drain_failure_blocks_later_use():
    device = FakeDevice()
    session = DeviceSession(device)
    session.connect()
    device.fail_drain = True
    with pytest.raises(RuntimeError, match="disconnected"):
        session.drain_lin()
    with pytest.raises(RuntimeError, match="not available"):
        session.read_sn(1000)
    session.close()


def test_queue_drain_is_bounded():
    device = FakeDevice()
    device.frames = list(range(1000))
    session = DeviceSession(device)
    session.connect()
    with pytest.raises(RuntimeError, match="did not drain"):
        session.drain_lin()
    assert not session.healthy
    session.close()


def test_can_is_initialized_once_and_cleared_between_cases():
    device = FakeDevice()
    session = DeviceSession(device)
    session.connect()
    session.prepare_can(0, 500000, True)
    session.clear_can()
    session.prepare_can(0, 500000, True)
    session.clear_can()
    with pytest.raises(RuntimeError, match="Only one CAN configuration"):
        session.prepare_can(1, 500000, True)
    session.close()
    assert device.calls.count("open") == 1
    assert device.calls.count("can_init") == 1
    assert device.calls.count("can_start") == 1
    assert device.calls.count("can_clear") == 4
    assert device.calls.count("close") == 1


@pytest.mark.parametrize("outcome", ["confirmed", "unverified", "transport_error"])
def test_upgrade_case_calls_public_method_with_configured_parameters(tmp_path, caplog, outcome):
    script = Path(__file__).resolve().parents[1] / "tests" / "Upgrade_test_01_001.py"
    spec = importlib.util.spec_from_file_location("upgrade_case", script)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    firmware = tmp_path / "radar_app.hex"
    firmware.write_bytes(b"mock firmware")

    class PublicDevice:
        def lin_upgrade(self, channel, firmware_file, **kwargs):
            self.call = (channel, firmware_file, kwargs)
            if outcome == "transport_error":
                raise TimeoutError("flash timed out")
            return {"log_file": "capture.csv", "bytes": 13, "blocks": 1,
                    "response_warnings": int(outcome == "unverified")}

    device = PublicDevice()
    session = SimpleNamespace(device=device, lin_channel=0)
    request = SimpleNamespace(node=SimpleNamespace(user_properties=[]))
    config = {"upgrade": {
        "firmware_file": str(firmware),
        "send_id": 0,
        "receive_id": 1,
        "enhanced_checksum": True,
        "frame_interval_ms": 10,
        "node": 1,
        "firmware_type": "APP",
        "verify_intermediate": False,
        "post_flash_wait_s": 300,
    }}

    if outcome == "transport_error":
        with pytest.raises(TimeoutError, match="flash timed out"):
            module.test_upgrade_01_001(session, config, request)
    elif outcome == "unverified":
        with pytest.raises(pytest.fail.Exception, match="Flash sequence sent, but 1 LIN replies remain unverified"):
            module.test_upgrade_01_001(session, config, request)
    else:
        module.test_upgrade_01_001(session, config, request)

    channel, passed_firmware, kwargs = device.call
    assert (channel, passed_firmware) == (0, str(firmware))
    log_file = Path(kwargs.pop("log_file"))
    assert log_file.parent == Path(__file__).resolve().parents[1] / "log"
    assert log_file.name.startswith("sdk_upgrade_") and log_file.suffix == ".csv"
    assert kwargs == {
        "send_id": 0,
        "receive_id": 1,
        "enhanced_checksum": True,
        "frame_interval_ms": 10,
        "node": 1,
        "firmware_type": "APP",
        "verify_intermediate": False,
        "post_flash_wait_s": 300,
    }
    if outcome == "transport_error":
        assert request.node.user_properties == [("upgrade_log", str(log_file))]
        assert "Placeholder:" not in caplog.text
    else:
        assert ("upgrade_log", "capture.csv") in request.node.user_properties
        assert ("firmware_bytes", 13) in request.node.user_properties
        assert ("firmware_blocks", 1) in request.node.user_properties
        assert ("response_warnings", int(outcome == "unverified")) in request.node.user_properties
        assert caplog.messages == [
            "Placeholder: power-off step not executed",
            "Placeholder: kick gesture step not executed",
        ]