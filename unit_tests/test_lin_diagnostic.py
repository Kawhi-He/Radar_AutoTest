"""Offline standard LIN framing, match rules and generated JSON integration.

Author: Kawhi.He. No native DLL or physical device is used.
"""

import copy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from GenaraApi.GeneralMethods import ToomossError
from qa_skills import QaSkillError, asserts, lin, run_steps
from qa_skills import diagnostic
from templates.lin_diagnostic_case import test as run_seed


class Clock:
    """Deterministic clock.

    Args: None.
    Returns: Fake clock.
    Author: Kawhi.He.
    """

    def __init__(self):
        """Initialize time. Args: None. Returns: None. Author: Kawhi.He."""
        self.now = 0.0

    def monotonic(self):
        """Read time. Args: None. Returns: Seconds. Author: Kawhi.He."""
        return self.now

    def sleep(self, seconds):
        """Advance time.

        Args: seconds: Delay.
        Returns: None.
        Author: Kawhi.He.
        """
        self.now += seconds


def frames(payload, nad=111):
    """Encode fake RX independently of the production request encoder.

    Args: payload: UDS bytes; nad: Node address.
    Returns: List of SF or FF/CF frames with five/six-byte data chunks.
    Author: Kawhi.He.
    """
    size = len(payload)
    if size <= 6:
        return [bytes([nad, size, *payload, *([0xFF] * (6 - size))])]
    encoded = [bytes([nad, 0x10 + size // 256, size % 256, *payload[:5]])]
    remaining = list(payload[5:])
    sequence = 1
    while remaining:
        chunk, remaining = remaining[:6], remaining[6:]
        encoded.append(bytes([
            nad, 0x20 + sequence, *chunk, *([0xFF] * (6 - len(chunk)))
        ]))
        sequence = (sequence + 1) % 16
    return encoded


class Bus:
    """Fake bus.

    Args: responses: Per-exchange frames.
    Returns: Bus.
    Author: Kawhi.He.
    """

    lin_channel = 0

    def __init__(self, responses):
        """Set RX.

        Args: responses: Frame groups.
        Returns: None.
        Author: Kawhi.He.
        """
        self.device = self
        self.responses = list(responses)
        self.rx = []
        self.tx = []
        self.drains = 0
        self.write_error = None
        self.read_error = None

    def require_healthy(self):
        """Fake health. Args: None. Returns: None. Author: Kawhi.He."""

    def drain_lin(self):
        """Load RX. Args: None. Returns: None. Author: Kawhi.He."""
        self.drains += 1
        self.rx = list(self.responses.pop(0)) if self.responses else []

    def lin_write(self, channel, pid, frame):
        """Record TX.

        Args: channel/pid/frame: Wire data.
        Returns: None.
        Author: Kawhi.He.
        """
        assert channel == 0 and pid == 0x3C and len(frame) == 8
        self.tx.append(frame)
        if self.write_error:
            raise self.write_error

    def lin_read(self, channel, pid):
        """Read RX.

        Args: channel/pid: Address.
        Returns: Bytes.
        Author: Kawhi.He.
        """
        assert channel == 0 and pid == 0x3D
        if self.read_error:
            raise self.read_error
        value = self.rx.pop(0) if self.rx else b""
        if isinstance(value, Exception):
            raise value
        return value


@pytest.fixture(name="clock", autouse=True)
def fake_clock(monkeypatch):
    """Use fake time.

    Args: monkeypatch: Fixture.
    Returns: Clock.
    Author: Kawhi.He.
    """
    value = Clock()
    monkeypatch.setattr(diagnostic, "time", value)
    return value


@pytest.mark.parametrize("size", [1, 6, 7, 26, 120, 4095])
def test_standard_exchange_roundtrip(size):
    """Check boundaries.

    Args: size: Payload size.
    Returns: None.
    Author: Kawhi.He.
    """
    payload = (bytes(range(256)) * 16)[:size]
    bus = Bus([frames(payload)])
    request = b"\x22" + payload[1:]
    assert lin.exchange(bus, request, timeout_s=30.0) == payload
    assert bus.tx == frames(request)
    assert bus.drains == 1
    if size == 26:
        assert bus.tx == [
            bytes.fromhex("6F 10 1A 22 01 02 03 04"),
            bytes.fromhex("6F 21 05 06 07 08 09 0A"),
            bytes.fromhex("6F 22 0B 0C 0D 0E 0F 10"),
            bytes.fromhex("6F 23 11 12 13 14 15 16"),
            bytes.fromhex("6F 24 17 18 19 FF FF FF"),
        ]


@pytest.mark.parametrize("payload", [
    b"\x62\xF1", b"\x7F\x22\x13", b"\x7F\x2E\x78",
])
def test_any_complete_response_including_pending(payload):
    """Do not interpret NRC.

    Args: payload: UDS.
    Returns: None.
    Author: Kawhi.He.
    """
    bus = Bus([frames(payload)])
    assert lin.exchange(bus, b"\x22\xF1\x00") == payload
    assert bus.tx == [bytes.fromhex("6F 03 22 F1 00 FF FF FF")]


def test_exchange_can_wait_for_final_response_after_pending_without_resend():
    """Continue RX polling after NRC 0x78 without repeating the request.

    Args: None.
    Returns: None; the fake transport verifies a single request transmission.
    Author: Kawhi.He.
    """
    bus = Bus([frames(b"\x7F\x31\x78") + frames(b"\x71\x01\xF0\x00")])

    response = lin.exchange(
        bus,
        b"\x31\x01\xF0\x00",
        wait_for_final_response=True,
        timeout_s=1.0,
    )

    assert response == b"\x71\x01\xF0\x00"
    assert bus.tx == [bytes.fromhex("6F 04 31 01 F0 00 FF FF")]
    assert bus.drains == 1


def test_wait_for_final_response_times_out_after_pending_without_resend():
    """Bound NRC 0x78 waiting by the original exchange budget.

    Args: None.
    Returns: None; the fake clock advances without real waiting.
    Author: Kawhi.He.
    """
    bus = Bus([frames(b"\x7F\x31\x78")])

    with pytest.raises(QaSkillError, match="timeout_s=0.05"):
        lin.exchange(
            bus,
            b"\x31\x01\xF0\x00",
            wait_for_final_response=True,
            timeout_s=0.05,
        )

    assert bus.tx == [bytes.fromhex("6F 04 31 01 F0 00 FF FF")]
    assert bus.drains == 1


def test_run_steps_waits_for_final_positive_response_after_pending():
    """Wait for a positive JSON-step response without retransmitting.

    Args: None.
    Returns: None; the fake transport verifies the final response and one TX.
    Author: Kawhi.He.
    """
    bus = Bus([frames(b"\x7F\x31\x78") + frames(b"\x71\x01\xF0\x00")])
    steps = [{
        "name": "routine start",
        "request_hex": "31 01 F0 00",
        "expect": {"mode": "exact", "value_hex": "71 01 F0 00"},
    }]

    assert run_steps(bus, steps) == {}
    assert bus.tx == [bytes.fromhex("6F 04 31 01 F0 00 FF FF")]
    assert bus.drains == 1


@pytest.mark.parametrize("expected", ["7F 31 78", "7F 31 22"])
def test_run_steps_preserves_expected_negative_first_response(expected):
    """Do not consume expected negative responses while waiting.

    Args: expected: Expected literal negative response.
    Returns: None; the fake transport verifies the first response is matched.
    Author: Kawhi.He.
    """
    first_response = bytes.fromhex(expected)
    bus = Bus([frames(first_response) + frames(b"\x71\x01\xF0\x00")])
    steps = [{
        "name": "expected negative response",
        "request_hex": "31 01 F0 00",
        "expect": {"mode": "exact", "value_hex": expected},
    }]

    assert run_steps(bus, steps) == {}
    assert bus.tx == [bytes.fromhex("6F 04 31 01 F0 00 FF FF")]
    assert bus.drains == 1


def test_zero_read_result_and_wrong_nad_are_polled_without_resend():
    """Poll only RX. Args: None. Returns: None. Author: Kawhi.He."""
    bus = Bus([[ToomossError("LIN_EX_MasterRead", 0)]
               + frames(b"\x7F\x22\x13", nad=1) + frames(b"\x62\xF1")])
    assert lin.exchange(bus, b"\x22") == b"\x62\xF1"
    assert len(bus.tx) == 1


@pytest.mark.parametrize("uds_request", [b"\x2E\xF1\x00", b"\x10\x01"])
def test_nonread_services_are_allowed_by_default(uds_request):
    """Allow writes and session changes without command-line approval.

    Args: uds_request: Non-0x22 UDS request.
    Returns: None; transport is fake.
    Author: Kawhi.He.
    """
    bus = Bus([frames(b"\x7F\x2E\x13")])
    assert lin.exchange(bus, uds_request) == b"\x7F\x2E\x13"
    assert len(bus.tx) == 1 and bus.drains == 1


@pytest.mark.parametrize("kwargs", [
    {"request": b""}, {"request": b"\x22" * 4096}, {"request": "22 F1 00"},
    {"nad": True}, {"nad": -1}, {"nad": 256}, {"nad": "6F"},
    {"timeout_s": True}, {"timeout_s": 0}, {"timeout_s": float("nan")},
    {"timeout_s": float("inf")}, {"allow_state_change": "yes"},
    {"wait_for_final_response": 1},
    {"request": b"\x2E\xF1\x00", "allow_state_change": False},
    {"request": b"\x10\x01", "allow_state_change": False},
])
def test_invalid_or_readonly_exchange_has_no_io(kwargs):
    """Reject pre-I/O.

    Args: kwargs: Inputs.
    Returns: None.
    Author: Kawhi.He.
    """
    bus = Bus([])
    options = {"request": b"\x22\xF1\x00", **kwargs}
    with pytest.raises(QaSkillError):
        lin.exchange(bus, **options)
    assert bus.tx == [] and bus.drains == 0


@pytest.mark.parametrize("kind", [
    "empty", "incomplete", "write_error", "read_error",
])
def test_failure_never_retransmits(kind):
    """Bound failures. Args: kind: Failure. Returns: None. Author: Kawhi.He."""
    bus = Bus(
        [[frames(bytes(range(26)))[0]]] if kind == "incomplete" else [[]]
    )
    if kind == "write_error":
        bus.write_error = ToomossError("LIN_EX_MasterWrite", -1)
    if kind == "read_error":
        bus.read_error = ToomossError("LIN_EX_MasterRead", -1)
    with pytest.raises(
        QaSkillError, match="no automatic request retry"
    ) as error:
        lin.exchange(
            bus, b"\x2E\xF1\x00", timeout_s=0.1, allow_state_change=True
        )
    assert error.value.__cause__ is not None
    assert len(bus.tx) == 1 and bus.drains == 1


@pytest.mark.parametrize("response", [
    [b"\x6F\x02\x62"],
    [bytes.fromhex("6F 00 FF FF FF FF FF FF")],
    [bytes.fromhex("6F 10 06 62 F1 00 01 02")],
    [bytes.fromhex("6F 10 08 62 F1 00 01 02"),
     bytes.fromhex("6F 22 03 04 05 FF FF FF")],
])
def test_malformed_response_fails(response):
    """Reject bad frames.

    Args: response: RX.
    Returns: None.
    Author: Kawhi.He.
    """
    bus = Bus([response])
    with pytest.raises(QaSkillError):
        lin.exchange(bus, b"\x22")
    assert len(bus.tx) == 1


def test_budget_includes_transmission_and_late_native_response(clock):
    """Check shared deadline.

    Args: clock: Fake clock.
    Returns: None.
    Author: Kawhi.He.
    """
    bus = Bus([frames(b"\x62")])
    with pytest.raises(QaSkillError):
        lin.exchange(
            bus, b"\x2E" + bytes(25), timeout_s=0.005,
            allow_state_change=True,
        )
    assert len(bus.tx) == 1
    bus = Bus([frames(b"\x62")])
    original = bus.lin_read

    def late_read(channel, pid):
        clock.now += 1
        return original(channel, pid)

    bus.lin_read = late_read
    with pytest.raises(QaSkillError):
        lin.exchange(bus, b"\x22", timeout_s=0.1)


@pytest.mark.parametrize("actual,expected,kwargs", [
    (b"\x62\xF1", b"\x62\xF1", {}),
    (b"\x62\xF1\x00\xFF", b"\x62\xF1", {"mode": "prefix", "length": 4}),
    (b"\x01\x7F\x22\x13", b"\x7F\x22", {"mode": "contains"}),
    (b"\x62\xA1", b"\x62\xA0", {"mode": "masked", "mask": b"\xFF\xF0"}),
])
def test_response_match_success(actual, expected, kwargs):
    """Check modes.

    Args: actual/expected/kwargs: Rule.
    Returns: None.
    Author: Kawhi.He.
    """
    assert asserts.assert_response(actual, expected, **kwargs) is None


@pytest.mark.parametrize("expected,kwargs", [
    (b"x", {}), (b"\x62", {"length": 3, "mode": "prefix"}),
    (b"", {}), (b"\x62", {"mode": "unknown"}),
    (b"\x62", {"mask": b"\xFF"}),
    (b"\x62", {"mode": "masked"}),
    (b"\x62", {"mode": "masked", "mask": b"\x00"}),
    (b"\x62", {"mode": "masked", "mask": b"\xFF\xFF"}),
    (b"\x62", {"length": True}), (b"\x62", {"length": 0}),
    (b"\x62", {"length": 2}),
])
def test_response_match_failure(expected, kwargs):
    """Reject mismatches/rules.

    Args: expected/kwargs: Rule.
    Returns: None.
    Author: Kawhi.He.
    """
    with pytest.raises(QaSkillError):
        asserts.assert_response(b"\x62", expected, **kwargs)


def example():
    """Load actual input. Args: None. Returns: Dict. Author: Kawhi.He."""
    path = (
        Path(__file__).resolve().parents[1]
        / "templates/lin_diagnostic_input.example.json"
    )
    return json.loads(path.read_text(encoding="utf-8"))


def test_readonly_write_sequence_preflight_prevents_even_first_read():
    """Gate whole plan. Args: None. Returns: None. Author: Kawhi.He."""
    bus = Bus([])
    with pytest.raises(QaSkillError, match="validate_steps"):
        run_steps(bus, example()["steps"], allow_state_change=False)
    assert bus.tx == [] and bus.drains == 0


@pytest.mark.parametrize("mutation", [
    "bad_hex", "unknown", "bad_expect", "duplicate", "empty",
])
def test_all_step_schemas_checked_before_first_request(mutation):
    """No partial validation.

    Args: mutation: Invalid field.
    Returns: None.
    Author: Kawhi.He.
    """
    steps = copy.deepcopy(example()["steps"])
    if mutation == "bad_hex":
        steps[1]["request_hex"] = "GG"
    elif mutation == "unknown":
        steps[1]["allow_state_change"] = True
    elif mutation == "bad_expect":
        steps[1]["expect"]["mask_hex"] = "FF"
    elif mutation == "duplicate":
        steps[1]["save_as"] = steps[0]["save_as"]
    else:
        steps = []
    bus = Bus([])
    with pytest.raises(QaSkillError):
        run_steps(bus, steps, allow_state_change=True)
    assert not bus.tx and not bus.drains


def test_user_case_literal_matching_and_save(capsys):
    """Exercise real JSON.

    Args: capsys: Capture.
    Returns: None.
    Author: Kawhi.He.
    """
    read_response = b"\x62\xF1"  # Deliberately only the user's minimum prefix.
    bus = Bus([frames(read_response), frames(b"\x7F\x22\x13")])
    result = run_steps(bus, example()["steps"])
    assert result == {
        "sn_response": read_response, "write_response": b"\x7F\x22\x13"
    }
    assert len(bus.tx) == 6  # One read frame plus five write frames.
    write = b"\x2E\xF1\x00" + bytes(range(23))
    assert bus.tx[1:] == frames(write)
    assert bus.tx == [
        bytes.fromhex("6F 03 22 F1 00 FF FF FF"),
        bytes.fromhex("6F 10 1A 2E F1 00 00 01"),
        bytes.fromhex("6F 21 02 03 04 05 06 07"),
        bytes.fromhex("6F 22 08 09 0A 0B 0C 0D"),
        bytes.fromhex("6F 23 0E 0F 10 11 12 13"),
        bytes.fromhex("6F 24 14 15 16 FF FF FF"),
    ]
    assert "SID differs" in capsys.readouterr().out


def test_mismatch_stops_later_steps():
    """Fail fast. Args: None. Returns: None. Author: Kawhi.He."""
    bus = Bus([frames(b"\x7F\x22\x13")])
    with pytest.raises(QaSkillError, match="Read and log"):
        run_steps(bus, example()["steps"], allow_state_change=True)
    assert len(bus.tx) == 1


def test_real_template_uses_default_readwrite_policy():
    """Run actual seed.

    Args: None.
    Returns: None.
    Author: Kawhi.He.
    """
    options = {"--lin-case-file": None}
    request = SimpleNamespace(
        config=SimpleNamespace(getoption=options.__getitem__)
    )
    bus = Bus([frames(b"\x62\xF1"), frames(b"\x7F\x22\x13")])
    assert run_seed(bus, request) is None
    assert len(bus.tx) == 6


def test_json_cannot_override_runtime_policy(tmp_path):
    """Reject JSON override.

    Args: tmp_path: Fixture.
    Returns: None.
    Author: Kawhi.He.
    """
    case = example()
    case["allow_state_change"] = True
    path = tmp_path / "case.json"
    path.write_text(json.dumps(case), encoding="utf-8")
    options = {"--lin-case-file": str(path)}
    request = SimpleNamespace(
        config=SimpleNamespace(getoption=options.__getitem__)
    )
    bus = Bus([])
    with pytest.raises(QaSkillError, match="load_diagnostic_case"):
        run_seed(bus, request)
    assert not bus.tx


def test_standalone_generated_case_matches_user_steps(capsys):
    """Verify the standalone script, not just its former JSON seed.

    Args: capsys: Captured case output.
    Returns: None. All LIN requests use the fake bus.
    Author: Kawhi.He.
    """
    from examples.generated.test_lin_sn_write_negative import test as run_case

    read_response = bytes.fromhex("62 F1 00") + bytes(range(23))
    bus = Bus([frames(read_response), frames(bytes.fromhex("7F 22 13"))])
    assert run_case(bus) is None
    assert bus.tx == [
        bytes.fromhex("6F 03 22 F1 00 FF FF FF"),
        bytes.fromhex("6F 10 1A 2E F1 00 00 01"),
        bytes.fromhex("6F 21 02 03 04 05 06 07"),
        bytes.fromhex("6F 22 08 09 0A 0B 0C 0D"),
        bytes.fromhex("6F 23 0E 0F 10 11 12 13"),
        bytes.fromhex("6F 24 14 15 16 FF FF FF"),
    ]
    output = capsys.readouterr().out
    assert "Step: 1" in output and "Step: 2" in output
    assert "Step: 3" in output and "SN HEX:" in output
    assert "expected echoed SID is 22" in output


def test_standalone_read_failure_never_sends_write():
    """Stop before writing when the read prefix does not match.

    Args: None.
    Returns: None.
    Author: Kawhi.He.
    """
    from examples.generated.test_lin_sn_write_negative import test as run_case

    bus = Bus([frames(bytes.fromhex("7F 22 13"))])
    with pytest.raises(QaSkillError, match="Step 2"):
        run_case(bus)
    assert bus.tx == [bytes.fromhex("6F 03 22 F1 00 FF FF FF")]
