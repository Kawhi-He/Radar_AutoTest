"""Offline contracts for ordinary LIN frame Skill APIs.

Author: Kawhi.He. No native driver or hardware is used.
"""

import pytest

from framework.session import DeviceSession
from GenaraApi import GeneralMethods as gm
from qa_skills import QaSkillError, lin


class FakeFrameDevice:
    """Record ordinary frame writes and serve configured reads.

    Args:
        received: A sequence of payload bytes or ToomossError instances.
    Returns:
        A fake device exposing the LIN methods used by the Skill.
    Author: Kawhi.He.
    """

    device_index = 7

    def __init__(self, received=()):
        self.received = list(received)
        self.sent = []
        self.read_ids = []

    def lin_write(self, channel, frame_id, data, *, enhanced_checksum=False):
        """Record a write and its checksum mode.

        Args:
            channel: LIN channel.
            frame_id: Six-bit frame ID.
            data: Payload bytes.
            enhanced_checksum: Checksum mode requested by the Skill.
        Returns:
            None.
        Author: Kawhi.He.
        """
        self.sent.append((channel, frame_id, data, enhanced_checksum))

    def lin_read(self, channel, frame_id):
        """Return the next configured payload or report no frame.

        Args:
            channel: LIN channel.
            frame_id: Six-bit frame ID to receive.
        Returns:
            The next payload bytes.
        Author: Kawhi.He.
        """
        self.read_ids.append((channel, frame_id))
        if not self.received:
            raise gm.ToomossError("LIN_EX_MasterRead", 0)
        result = self.received.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


def make_bus(received=()):
    """Build a healthy framework session around the fake device.

    Args:
        received: Configured ordinary frame read results.
    Returns:
        A connected DeviceSession using LIN channel 2.
    Author: Kawhi.He.
    """
    bus = DeviceSession(FakeFrameDevice(received), lin_channel=2)
    bus.connected = True
    return bus


def test_send_screenshot_frame_with_enhanced_checksum():
    bus = make_bus()
    lin.send_frame(
        bus, 0x13, bytes.fromhex("20 00 00 00 64 00 11"),
        enhanced_checksum=True,
    )
    assert bus.device.sent == [
        (2, 0x13, bytes.fromhex("20 00 00 00 64 00 11"), True)
    ]


def test_read_screenshot_response_frame_payload():
    response = bytes.fromhex("00 FF FF FF FF FF FF")
    bus = make_bus([gm.ToomossError("LIN_EX_MasterRead", 0), response])
    actual = lin.read_frame(bus, 0x14, timeout_s=0.2)
    assert actual == response
    assert bus.device.read_ids == [(2, 0x14), (2, 0x14)]


def test_invalid_send_parameters_never_touch_device():
    bus = make_bus()
    for frame_id, data, enhanced_checksum, message in [
        (64, b"\0", False, "frame_id"),
        (True, b"\0", False, "frame_id"),
        (1, b"", False, "data"),
        (1, bytes(9), False, "data"),
        (1, bytearray(b"\0"), False, "data"),
        (1, b"\0", 1, "enhanced_checksum"),
    ]:
        with pytest.raises(QaSkillError, match=message):
            lin.send_frame(
                bus, frame_id, data,
                enhanced_checksum=enhanced_checksum,
            )
    assert bus.device.sent == []


@pytest.mark.parametrize("frame_id,timeout_s,message", [
    (64, 0.1, "frame_id"),
    (True, 0.1, "frame_id"),
    (1, 0, "timeout_s"),
    (1, float("nan"), "timeout_s"),
    (1, True, "timeout_s"),
])
def test_invalid_receive_parameters_never_read(
    frame_id, timeout_s, message,
):
    bus = make_bus()
    with pytest.raises(QaSkillError, match=message):
        lin.read_frame(bus, frame_id, timeout_s=timeout_s)
    assert bus.device.read_ids == []


def test_read_timeout_does_not_retransmit_any_frame(monkeypatch):
    class Clock:
        now = 0.0

        def monotonic(self):
            return self.now

        def sleep(self, seconds):
            self.now += seconds

    clock = Clock()
    monkeypatch.setattr(lin, "time", clock)
    bus = make_bus()
    lin.send_frame(bus, 0x13, b"\x20")
    with pytest.raises(QaSkillError, match="no LIN frame"):
        lin.read_frame(bus, 0x14, timeout_s=0.03)
    assert len(bus.device.sent) == 1
    assert len(bus.device.read_ids) > 0


def test_receive_transport_failure_preserves_cause():
    original = gm.ToomossError("LIN_EX_MasterRead", -1)
    bus = make_bus([original])
    with pytest.raises(QaSkillError) as error:
        lin.read_frame(bus, 0x14, timeout_s=0.1)
    assert error.value.__cause__ is original
    assert error.value.action == "read_frame"


def test_unhealthy_bus_rejects_send_without_io():
    bus = make_bus()
    bus.healthy = False
    with pytest.raises(QaSkillError, match="not available"):
        lin.send_frame(bus, 0x13, b"\x20")
    assert bus.device.sent == []
