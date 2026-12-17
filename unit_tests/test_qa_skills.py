"""Offline Skill contracts, transport budgets and generated-template tests.

Author: Kawhi.He. All hardware is fake; no native DLL is loaded.
"""

from dataclasses import FrozenInstanceError
from pathlib import Path

import pytest

from framework.session import DeviceSession
from GenaraApi import GeneralMethods as gm
from qa_skills import LinReading, QaSkillError, asserts, lin
from templates.lin_readonly_case import test_generated_readonly_sn as run_seed


class Clock:
    """Provide deterministic seconds for timeout/retry tests.

    Args:
        None.
    Returns:
        A controllable clock starting at zero seconds.
    Author: Kawhi.He.
    """

    def __init__(self):
        """Start the fake clock at zero seconds.

        Args:
            None.
        Returns:
            None.
        Author: Kawhi.He.
        """
        self.now = 0.0

    def monotonic(self):
        """Read the current fake time.

        Args:
            None.
        Returns:
            Current simulated time in seconds.
        Author: Kawhi.He.
        """
        return self.now

    def sleep(self, seconds):
        """Advance fake time without waiting.

        Args:
            seconds: Simulated duration to add.
        Returns:
            None.
        Author: Kawhi.He.
        """
        self.now += seconds


def response_frames(payload, nad=111):
    """Encode fake response frames for offline tests.

    Args:
        payload: Complete diagnostic response bytes.
        nad: Node address included in each frame.
    Returns:
        Ordered list of padded LIN frame bytes.
    Author: Kawhi.He.
    """
    if len(payload) <= 6:
        return [(bytes([nad, len(payload)]) + payload).ljust(8, b"\xFF")]
    frames = [
        bytes([nad, 0x10 | (len(payload) >> 8), len(payload) & 255])
        + payload[:5]
    ]
    for sequence, offset in enumerate(range(5, len(payload), 6), 1):
        frames.append(
            (bytes([nad, 0x20 | (sequence & 15)])
             + payload[offset:offset + 6]).ljust(8, b"\xFF")
        )
    return frames


class FakeDevice:
    """Respond to reads without SDK access; record all outgoing requests.

    Args:
        payload: Response bytes, or None to simulate no response.
        nad: Node address for fake response frames.
    Returns:
        A fake LIN device with request and receive tracking.
    Author: Kawhi.He.
    """

    device_index = 7

    def __init__(self, payload, nad=111):
        """Initialize the fake response and empty request tracking.

        Args:
            payload: Response bytes, or None to simulate no response.
            nad: Node address for fake response frames.
        Returns:
            None.
        Author: Kawhi.He.
        """
        self.payload = payload
        self.nad = nad
        self.sent = []
        self.pending = []
        self.receive_calls = 0

    def lin_write(self, channel, frame_id, data):
        """Record a request and queue the configured fake response.

        Args:
            channel: LIN channel used for the request.
            frame_id: Outgoing frame identifier.
            data: Outgoing frame data.
        Returns:
            None.
        Author: Kawhi.He.
        """
        self.sent.append((channel, frame_id, data))
        if self.payload is not None:
            self.pending = response_frames(self.payload, self.nad)

    def lin_read(self, channel, frame_id):
        """Consume the next queued response frame.

        Args:
            channel: Requested LIN channel, expected to be 2.
            frame_id: Requested diagnostic response identifier.
        Returns:
            Next frame bytes; raises ToomossError when the queue is empty.
        Author: Kawhi.He.
        """
        assert channel == 2
        assert frame_id == 0x3D
        if not self.pending:
            raise gm.ToomossError("LIN_EX_MasterRead", 0)
        return self.pending.pop(0)

    def receive_lin(self, channel, *, max_frames):
        """Count a receive operation and clear pending fake frames.

        Args:
            channel: Requested LIN channel, expected to be 2.
            max_frames: Queue-drain batch size, expected to be 100.
        Returns:
            An empty list.
        Author: Kawhi.He.
        """
        assert channel == 2
        assert max_frames == 100
        self.receive_calls += 1
        self.pending.clear()
        return []


def make_bus(payload, nad=111):
    """Build a real DeviceSession bound only to a fake LIN device.

    Args:
        payload: Response bytes, or None to simulate no response.
        nad: Node address for fake response frames.
    Returns:
        A connected DeviceSession using fake hardware on LIN channel 2.
    Author: Kawhi.He.
    """
    bus = DeviceSession(FakeDevice(payload, nad), lin_channel=2)
    bus.connected = True
    return bus


@pytest.mark.parametrize("api,did,length,command,raw", [
    (lin.read_sn, 0xF100, 23, "6F 03 22 F1 00 FF FF FF", True),
    (lin.read_hardware_version, 0xF193, 3, "6F 03 22 F1 93 FF FF FF", True),
    (lin.read_software_version, 0xF195, 64, "03 22 F1 95", False),
])
def test_reading_contract_and_argument_forwarding(
    monkeypatch, api, did, length, command, raw,
):
    data = b"A" * length
    payload = b"\x62" + did.to_bytes(2, "big") + data
    seen = []

    def exchange(bus, **kwargs):
        assert bus.lin_channel == 2
        seen.append(kwargs)
        return payload

    monkeypatch.setattr(gm, "lin_uds_send_and_receive", exchange)
    result = api(make_bus(payload), timeout_s=0.25)
    assert result == LinReading(did, data, payload, "A" * length)
    assert seen[0]["cmd_hex"] == command
    assert seen[0]["raw_frame"] is raw
    assert seen[0]["nad"] == 111
    assert seen[0]["timeout_s"] == 0.25
    with pytest.raises(FrozenInstanceError):
        result.data = b"changed"


@pytest.mark.parametrize("api,payload,wire", [
    (
        lin.read_sn, b"\x62\xF1\x00" + bytes(range(23)),
        "6F 03 22 F1 00 FF FF FF",
    ),
    (lin.read_hardware_version, b"\x62\xF1\x93H04", "6F 03 22 F1 93 FF FF FF"),
    (
        lin.read_software_version,
        b"\x62\xF1\x95" + b"v1\0".ljust(64, b"\0"),
        "7F 03 22 F1 95 FF FF FF",
    ),
    (lin.enter_customer_mode, b"\x50\x01", "6F 02 10 01 FF FF FF FF"),
    (lin.enter_fct_mode, b"\x50\x62", "6F 06 10 62 52 24 64 59"),
])
def test_business_actions_reuse_exact_existing_wire_format(api, payload, wire):
    bus = make_bus(payload)
    result = api(bus)
    assert bus.device.sent == [(2, 0x3C, bytes.fromhex(wire))]
    if isinstance(result, LinReading):
        assert result.payload == payload
        assert result.data == payload[3:]
    else:
        assert result is None


@pytest.mark.parametrize("data,text", [
    (b"AG" + b"1" * 21, "AG" + "1" * 21),
    (bytes(range(23)), None),
    (b"AB\0" + b"C" * 20, "AB"),
])
def test_text_is_only_a_display_prefix(data, text):
    reading = lin.read_sn(make_bus(b"\x62\xF1\x00" + data))
    assert reading.data == data
    assert reading.text == text


@pytest.mark.parametrize("api", [
    lin.read_sn, lin.read_software_version, lin.read_hardware_version,
    lin.enter_customer_mode, lin.enter_fct_mode,
])
@pytest.mark.parametrize("bad", ["0x6F", -1, 256, True, None, 1.5])
def test_all_actions_reject_bad_nad_before_io(api, bad):
    bus = make_bus(None)
    with pytest.raises(QaSkillError, match="nad must") as error:
        api(bus, nad=bad)
    assert error.value.action == api.__name__
    assert bus.device.sent == []


@pytest.mark.parametrize("bad", [
    0, -0.1, float("nan"), float("inf"), "3", True, None,
])
def test_invalid_timeout_is_unified_and_never_touches_hardware(bad):
    bus = make_bus(None)
    with pytest.raises(QaSkillError, match="timeout_s must"):
        lin.read_sn(bus, timeout_s=bad)
    assert bus.device.sent == []


@pytest.mark.parametrize("response", [
    None, b"", b"\x62\xF1\x00" + bytes(22), b"\x62\xF1\x93" + bytes(23),
])
def test_missing_or_malformed_read_never_silently_succeeds(
    monkeypatch, response,
):
    monkeypatch.setattr(
        gm, "lin_uds_send_and_receive", lambda *a, **k: response
    )
    with pytest.raises(QaSkillError) as error:
        lin.read_sn(make_bus(None))
    assert error.value.action == "read_sn"
    assert "UTA0504[index=7,LIN=2]" in str(error.value)
    assert "expected" in error.value.reason


def test_driver_failure_has_device_action_reason_and_original_cause(
    monkeypatch,
):
    original = OSError("USB disconnected")

    def fail(*args, **kwargs):
        raise original

    monkeypatch.setattr(gm, "lin_uds_send_and_receive", fail)
    with pytest.raises(QaSkillError) as error:
        lin.read_sn(make_bus(None))
    assert error.value.__cause__ is original
    assert "read_sn" in str(error.value)
    assert "USB disconnected" in str(error.value)
    assert "elapsed_s=" in str(error.value)


def test_unhealthy_session_does_not_send():
    bus = make_bus(None)
    bus.healthy = False
    with pytest.raises(QaSkillError, match="not available"):
        lin.read_sn(bus)
    assert bus.device.sent == []


def test_retry_uses_the_same_total_budget(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(gm, "time", clock)
    monkeypatch.setattr(lin, "time", clock)
    bus = make_bus(None)
    with pytest.raises(QaSkillError, match="timeout_s=1.3"):
        lin.read_sn(bus, timeout_s=1.3)
    assert clock.now == pytest.approx(1.3)
    assert len(bus.device.sent) == 2
    assert bus.device.receive_calls == 1


def test_short_budget_does_not_start_a_second_attempt(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(gm, "time", clock)
    bus = make_bus(None)
    with pytest.raises(QaSkillError):
        lin.read_sn(bus, timeout_s=0.02)
    assert clock.now == pytest.approx(0.02)
    assert len(bus.device.sent) == 1


def test_late_native_response_is_not_accepted(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(gm, "time", clock)
    bus = make_bus(b"\x50\x01")
    original = bus.device.lin_read

    def late_read(channel, frame_id):
        clock.now += 1.0
        return original(channel, frame_id)

    bus.device.lin_read = late_read
    with pytest.raises(QaSkillError):
        lin.enter_customer_mode(bus, timeout_s=0.05)
    assert len(bus.device.sent) == 1


def test_legacy_omitted_budget_keeps_two_attempt_windows(monkeypatch):
    clock = Clock()
    monkeypatch.setattr(gm, "time", clock)
    bus = make_bus(None)
    result = gm.lin_uds_send_and_receive(
        bus, step_desc="legacy", cmd_hex="6F 02 10 01 FF FF FF FF",
        expected_response="6F 02 50 01", raw_frame=True,
    )
    assert result is None
    assert len(bus.device.sent) == 2
    assert 2.4 <= clock.now < 2.45


def test_assertion_includes_expected_actual_and_utc_time():
    assert asserts.assert_equal(b"a", b"a", label="SN") is None
    with pytest.raises(QaSkillError) as error:
        asserts.assert_equal(b"wrong", b"right", label="SN")
    message = str(error.value)
    for item in (
        "SN", "expected=b'right'", "actual=b'wrong'", "when=", "+00:00"
    ):
        assert item in message


def test_exact_generation_seed_runs_on_fake_transport():
    sn = b"AG" + b"1" * 21
    bus = make_bus(b"\x62\xF1\x00" + sn)
    run_seed(
        bus, {"skills_readonly": {
            "expected_sn_hex": sn.hex(), "timeout_s": 0.5,
        }}
    )
    assert len(bus.device.sent) == 2
    assert all(sent[2][2] == 0x22 for sent in bus.device.sent)


@pytest.mark.parametrize("config", [
    {"skills_readonly": []},
    {"skills_readonly": {"expected_sn_hex": "00"}},
    {"skills_readonly": {"expected_sn_hex": "not hex"}},
    {"skills_readonly": {"nad": "0x6F"}},
    {"skills_readonly": {"timeout_s": float("nan")}},
])
def test_template_bad_config_fails_before_communication(config):
    bus = make_bus(None)
    with pytest.raises(QaSkillError, match="validate_readonly_case_config"):
        run_seed(bus, config)
    assert bus.device.sent == []


def test_template_compiles_without_placeholders():
    path = (
        Path(__file__).resolve().parents[1] / "templates"
        / "lin_readonly_case.py"
    )
    compile(path.read_text(encoding="utf-8"), str(path), "exec")
