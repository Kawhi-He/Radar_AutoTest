"""Offline contracts for ordinary LIN frame Skill APIs.

Author: Kawhi.He. No native driver or hardware is used.
"""

import threading
import time

import pytest

from framework.session import DeviceSession
from framework.kick_lin_activation import KICK_LIN_NORMAL_SCHEDULE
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


def test_send_frame_with_enhanced_checksum():
    bus = make_bus()
    lin.send_frame(
        bus, 0x13, bytes.fromhex("20 00 00 00 00 00 00 11"),
        enhanced_checksum=True,
    )
    assert bus.device.sent == [
        (2, 0x13, bytes.fromhex("20 00 00 00 00 00 00 11"), True)
    ]


def test_exchange_frame_reserves_response_from_keepalive():
    response = bytes.fromhex("00 FF FF FF FF FF FF FF")

    class TransactionDevice(FakeFrameDevice):
        def lin_read(self, channel, frame_id):
            if threading.current_thread().name == "lin-keepalive":
                raise gm.ToomossError("LIN_EX_MasterRead", 0)
            self.read_ids.append((channel, frame_id))
            return response

    device = TransactionDevice()
    bus = DeviceSession(device, lin_channel=2)
    bus.connected = True
    keepalive_polling = threading.Event()
    original_read_lin = bus.read_lin

    def observe_keepalive_poll(frame_id):
        if threading.current_thread().name == "lin-keepalive":
            keepalive_polling.set()
        return original_read_lin(frame_id)

    bus.read_lin = observe_keepalive_poll
    with lin.keep_active(bus, [("read", 0x14)], interval_s=0.005):
        assert keepalive_polling.wait(timeout=1.0)
        actual = lin.exchange_frame(
            bus, 0x13, bytes.fromhex("20 00 00 00 00 00 00 11"), 0x14,
            timeout_s=0.2, enhanced_checksum=True,
        )

    assert actual == response
    assert device.sent == [
        (2, 0x13, bytes.fromhex("20 00 00 00 00 00 00 11"), True)
    ]
    assert device.read_ids == [(2, 0x14)]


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


def test_exchange_frame_validates_response_and_timeout_before_send():
    bus = make_bus()
    for rx_frame_id, timeout_s in [(64, 0.1), (0x14, 0)]:
        with pytest.raises(QaSkillError):
            lin.exchange_frame(
                bus, 0x13, b"\x00", rx_frame_id,
                timeout_s=timeout_s,
            )
    assert bus.device.sent == []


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


def test_keepalive_continues_during_diagnostic_exchange_without_rx_mixup():
    class KeepaliveDevice(FakeFrameDevice):
        def __init__(self):
            super().__init__()
            self.keepalive_count = 0
            self.first_keepalive = threading.Event()
            self.first_scheduled_read = threading.Event()

        def receive_lin(self, channel, max_frames=100):
            del channel, max_frames
            return []

        def lin_write(
            self, channel, frame_id, data, *, enhanced_checksum=False
        ):
            super().lin_write(
                channel, frame_id, data,
                enhanced_checksum=enhanced_checksum,
            )
            if frame_id == 0x14:
                self.keepalive_count += 1
                self.first_keepalive.set()

        def lin_read(self, channel, frame_id):
            self.read_ids.append((channel, frame_id))
            if frame_id == 0x15:
                self.first_scheduled_read.set()
                return bytes.fromhex("AA BB CC DD EE FF 00 11")
            if frame_id != 0x3D:
                raise AssertionError(
                    "unexpected LIN read frame ID"
                )
            if self.keepalive_count < 3:
                raise gm.ToomossError("LIN_EX_MasterRead", 0)
            return bytes.fromhex("6F 03 62 F1 00 FF FF FF")

    device = KeepaliveDevice()
    bus = DeviceSession(device, lin_channel=2)
    bus.connected = True

    with lin.keep_active(
        bus, [
            ("read", 0x15),
            (0x14, bytes.fromhex("00 FF FF FF FF FF FF")),
        ],
        interval_s=0.005,
    ):
        assert device.first_keepalive.wait(timeout=1.0)
        assert device.first_scheduled_read.wait(timeout=1.0)
        response = lin.exchange(bus, bytes.fromhex("22 F1 00"), timeout_s=1.0)

    assert response == bytes.fromhex("62 F1 00")
    assert device.keepalive_count >= 3
    assert (2, 0x15) in device.read_ids
    assert (2, 0x3D) in device.read_ids
    assert any(frame_id == 0x14 for _, frame_id, _, _ in device.sent)


def test_keepalive_repeats_complete_schedule_on_cycle_period():
    class CycleDevice(FakeFrameDevice):
        def __init__(self):
            super().__init__()
            self.enough_writes = threading.Event()
            self.write_times = []

        def lin_write(
            self, channel, frame_id, data, *, enhanced_checksum=False
        ):
            super().lin_write(
                channel, frame_id, data,
                enhanced_checksum=enhanced_checksum,
            )
            self.write_times.append(time.monotonic())
            if len(self.sent) >= 4:
                self.enough_writes.set()

    device = CycleDevice()
    bus = DeviceSession(device, lin_channel=2)
    bus.connected = True
    frames = [(0x14, b"\x01"), (0x15, b"\x02")]

    with lin.keep_active(bus, frames, cycle_interval_s=0.05):
        assert device.enough_writes.wait(timeout=1.0)

    assert [frame_id for _, frame_id, _, _ in device.sent[:4]] == [
        0x14, 0x15, 0x14, 0x15,
    ]
    cycle_gap = device.write_times[2] - device.write_times[0]
    assert 0.04 <= cycle_gap < 0.5
    first_cycle = device.sent[0]
    assert first_cycle[2] == b"\x01"


@pytest.mark.parametrize("kwargs", [
    {},
    {"interval_s": 0.01, "cycle_interval_s": 0.01},
])
def test_keepalive_requires_exactly_one_interval_mode(kwargs):
    bus = make_bus()
    with pytest.raises(ValueError, match="exactly one"):
        with lin.keep_active(bus, [(0x14, b"\x00")], **kwargs):
            pytest.fail("invalid interval selection must not start")


@pytest.mark.parametrize("frames,interval_s", [
    ([], 0.01),
    ([(0x3C, b"\x00")], 0.01),
    ([(0x3D, b"\x00")], 0.01),
    ([(0x14, b"\x00")], 0),
    ([(0x14, bytes(9))], 0.01),
])
def test_keepalive_rejects_invalid_schedule(frames, interval_s):
    bus = make_bus()
    with pytest.raises(ValueError):
        with lin.keep_active(bus, frames, interval_s=interval_s):
            pytest.fail("invalid keepalive schedule must not start")


def test_keepalive_reserved_read_id_cannot_be_read_by_foreground():
    bus = make_bus()
    with lin.keep_active(bus, [("read", 0x15)], interval_s=0.01):
        with pytest.raises(QaSkillError, match="polled by keepalive"):
            lin.read_frame(bus, 0x15, timeout_s=0.1)
    assert bus.healthy


def test_kick_activation_uses_lcf_normal_schedule_with_detection_on():
    class ScheduleDevice(FakeFrameDevice):
        def __init__(self):
            super().__init__()
            self.operations = []
            self.schedule_complete = threading.Event()

        def lin_write(
            self, channel, frame_id, data, *, enhanced_checksum=False
        ):
            super().lin_write(
                channel, frame_id, data,
                enhanced_checksum=enhanced_checksum,
            )
            self.operations.append(("write", frame_id))
            if len(self.operations) == 6:
                self.schedule_complete.set()

        def lin_read(self, channel, frame_id):
            self.read_ids.append((channel, frame_id))
            self.operations.append(("read", frame_id))
            if len(self.operations) == 6:
                self.schedule_complete.set()
            if frame_id == 0x14:
                return bytes.fromhex("00 FF FF FF FF FF FF FF")
            raise gm.ToomossError("LIN_EX_MasterRead", 0)

    device = ScheduleDevice()
    bus = DeviceSession(device, lin_channel=2)
    bus.connected = True

    with lin.keep_active(
        bus, KICK_LIN_NORMAL_SCHEDULE, interval_s=0.001,
    ):
        assert device.schedule_complete.wait(timeout=1.0)

    assert device.operations[:6] == [
        ("write", 0x13),
        ("read", 0x15),
        ("read", 0x14),
        ("write", 0x16),
        ("read", 0x17),
        ("write", 0x18),
    ]
    assert device.sent[:3] == [
        (2, 0x13, bytes.fromhex("20 00 00 00 00 00 00 11"), True),
        (2, 0x16, bytes.fromhex("00 00 FF FF 00 00 00 00"), True),
        (2, 0x18, bytes.fromhex("FF FF 00 00 00 00 00 00"), True),
    ]
    assert device.sent[0][2][0] & 0x20
