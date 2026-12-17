"""Exercise the document-generated case using only public Skill objects.

Args:
    None. Pytest supplies monkeypatch to individual tests.
Returns:
    None. No hardware fixture or private driver is accessed.
Author: Kawhi.He.
"""

import pytest

from qa_skills import lin, LinReading, QaSkillError
from examples.generated import test_sn_stability as generated_case


def make_reading(data):
    """Build a public reading with no printable ASCII prefix.

    Args:
        data: Binary SN bytes, including malformed lengths for negative tests.
    Returns:
        LinReading with the supplied bytes and documented response prefix.
    Author: Kawhi.He.
    """
    return LinReading(
        did=0xF100, data=data, payload=b"\x62\xf1\x00" + data, text=None
    )


def install_reader(monkeypatch, outcomes):
    """Replace only public lin.read_sn with a strict-signature scripted fake.

    Args:
        monkeypatch: Pytest's scoped public-attribute patching fixture.
        outcomes: Ordered LinReading results or exceptions to raise unchanged.
    Returns:
        List recording every bus, NAD, and timeout passed to the fake.
    Author: Kawhi.He.
    """
    calls = []
    pending = iter(outcomes)

    def fake_read_sn(lin_bus, *, nad=111, timeout_s=3.0):
        """Return or raise the next scripted outcome without device access.

        Args:
            lin_bus: Opaque sentinel passed by the generated function.
            nad: Keyword-only LIN node address.
            timeout_s: Keyword-only cooperative budget in seconds.
        Returns:
            The next LinReading; scripted exceptions are raised unchanged.
        Author: Kawhi.He.
        """
        calls.append((lin_bus, nad, timeout_s))
        outcome = next(pending)
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome

    monkeypatch.setattr(lin, "read_sn", fake_read_sn)
    return calls


def test_stable_binary_sn_passes(monkeypatch):
    """Accept complete equal binary SNs without imposing a fixed expected SN.

    Args:
        monkeypatch: Pytest public-API patching fixture.
    Returns:
        None after verifying two reads and the public defaults.
    Author: Kawhi.He.
    """
    bus = object()
    data = bytes(range(23))
    calls = install_reader(
        monkeypatch, [make_reading(data), make_reading(data)]
    )
    config = {"skills_readonly": {"expected_sn_hex": "ff" * 23}}

    assert generated_case.test_sn_stability(bus, config) is None
    assert calls == [(bus, 111, 3.0), (bus, 111, 3.0)]


def test_different_sn_bytes_raise_skill_error(monkeypatch):
    """Reject different binary tails even when both display texts are None.

    Args:
        monkeypatch: Pytest public-API patching fixture.
    Returns:
        None after observing QaSkillError for the full-byte mismatch.
    Author: Kawhi.He.
    """
    first = bytes(range(23))
    second = first[:-1] + b"\xff"
    calls = install_reader(
        monkeypatch, [make_reading(first), make_reading(second)]
    )

    with pytest.raises(QaSkillError, match="SN stability"):
        generated_case.test_sn_stability(object(), {})
    assert len(calls) == 2


@pytest.mark.parametrize("failure_index", [0, 1])
@pytest.mark.parametrize("error_type", [QaSkillError, RuntimeError])
def test_api_exception_propagates_unchanged(
    monkeypatch, failure_index, error_type
):
    """Preserve API exception identity and stop without outer retries.

    Args:
        monkeypatch: Pytest public-API patching fixture.
        failure_index: Zero-based read at which the fake raises.
        error_type: Public Skill error or an unexpected runtime exception.
    Returns:
        None after checking exception identity and the exact call count.
    Author: Kawhi.He.
    """
    error = (
        QaSkillError("fake LIN", "read_sn", "scripted failure")
        if error_type is QaSkillError
        else RuntimeError("scripted failure")
    )
    outcomes = [make_reading(bytes(range(23)))] * failure_index + [error]
    calls = install_reader(monkeypatch, outcomes)

    with pytest.raises(error_type) as caught:
        generated_case.test_sn_stability(object(), {})
    assert caught.value is error
    assert len(calls) == failure_index + 1


@pytest.mark.parametrize("config,nad,timeout_s", [
    ({}, 111, 3.0),
    ({"skills_readonly": {}}, 111, 3.0),
    ({"skills_readonly": {"nad": 42, "timeout_s": 0.75}}, 42, 0.75),
])
def test_read_parameters_are_forwarded(monkeypatch, config, nad, timeout_s):
    """Forward configured or default NAD and budgets to both calls.

    Args:
        monkeypatch: Pytest public-API patching fixture.
        config: Lab settings supplied directly to the generated case.
        nad: Expected node address.
        timeout_s: Expected per-call budget in seconds.
    Returns:
        None after verifying both strict-signature calls.
    Author: Kawhi.He.
    """
    bus = object()
    data = bytes(range(23))
    calls = install_reader(
        monkeypatch, [make_reading(data), make_reading(data)]
    )

    generated_case.test_sn_stability(bus, config)
    assert calls == [(bus, nad, timeout_s), (bus, nad, timeout_s)]


@pytest.mark.parametrize("read_index", [0, 1])
@pytest.mark.parametrize("length", [22, 24])
def test_each_sn_must_be_exactly_23_bytes(monkeypatch, read_index, length):
    """Check both result lengths explicitly even when a fake violates the API.

    Args:
        monkeypatch: Pytest public-API patching fixture.
        read_index: Zero-based result replaced with a malformed reading.
        length: Invalid SN length in bytes.
    Returns:
        None after observing the documented assertion error type.
    Author: Kawhi.He.
    """
    outcomes = [make_reading(bytes(range(23))), make_reading(bytes(range(23)))]
    outcomes[read_index] = make_reading(bytes(range(length)))
    install_reader(monkeypatch, outcomes)

    with pytest.raises(QaSkillError, match="SN byte count"):
        generated_case.test_sn_stability(object(), {})
