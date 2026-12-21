"""Offline tests for the serial electrical-meter Skill.

Author: Kawhi.He. Tests use fake serial responses and never open COM ports.
"""

import json

import pytest

from framework import runtime_params
from qa_skills import QaSkillError
from qa_skills import electrical_meter as meter_skill


class FakeSerial:
    """Record SUI-201 commands and return preloaded response lines.

    Args:
        responses: Ordered serial response lines.
    Returns:
        A serial-like object for deterministic unit tests.
    Author: Kawhi.He.
    """

    def __init__(self, responses):
        self.responses = list(responses)
        self.writes = []
        self.closed = False
        self.reset_calls = 0

    def reset_input_buffer(self):
        self.reset_calls += 1

    def write(self, payload):
        self.writes.append(payload)
        return len(payload)

    def readline(self):
        return self.responses.pop(0) if self.responses else b""

    def close(self):
        self.closed = True


class FakeClock:
    """Advance monotonic time only when the statistics loop sleeps.

    Args:
        None.
    Returns:
        A deterministic fake clock starting at zero.
    Author: Kawhi.He.
    """

    def __init__(self):
        self.now = 0.0

    def monotonic(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


SAMPLE_RESPONSE = (
    b" | V:    11.9849V | I:     0.0717A | P:    0.8590W "
    b"| W:       0.80Wh  |\r\n"
)


def test_snapshot_sends_exact_documented_debug_command_and_parses_all_fields():
    connection = FakeSerial([SAMPLE_RESPONSE])
    meter = meter_skill.ElectricalMeter("COM54", serial_connection=connection)

    result = meter.read_snapshot()

    assert result.voltage_v == pytest.approx(11.9849)
    assert result.current_a == pytest.approx(0.0717)
    assert result.power_w == pytest.approx(0.8590)
    assert result.energy_wh == pytest.approx(0.80)
    assert result.raw == SAMPLE_RESPONSE.decode("ascii").strip()
    assert connection.writes == [b">>GetVal"]
    assert connection.reset_calls == 1


@pytest.mark.parametrize(
    "api,value,unit",
    [
        (meter_skill.read_current, 0.0717, "A"),
        (meter_skill.read_voltage, 11.9849, "V"),
    ],
)
def test_instantaneous_apis_use_the_documented_snapshot(api, value, unit):
    connection = FakeSerial([SAMPLE_RESPONSE])
    meter = meter_skill.ElectricalMeter("COM54", serial_connection=connection)

    result = api(meter)

    assert result == meter_skill.MeterReading(value, unit)
    assert connection.writes == [b">>GetVal"]


@pytest.mark.parametrize(
    "response", [
        b"", b"not a meter response\r\n",
        b"V: nanV I: 1A P: 1W W: 1Wh\r\n",
        b"V: 1V I: infA P: 1W W: 1Wh\r\n",
    ]
)
def test_invalid_or_missing_serial_response_is_a_skill_error(response):
    meter = meter_skill.ElectricalMeter(
        "COM54", serial_connection=FakeSerial([response])
    )

    with pytest.raises(QaSkillError) as caught:
        meter_skill.read_current(meter)

    assert caught.value.action == "read_snapshot"
    assert caught.value.__cause__ is not None


@pytest.mark.parametrize("duration,interval", [
    (0, 0.1), (-1, 0.1), (float("nan"), 0.1), (1, 0), (1, True),
])
def test_invalid_sampling_window_fails_before_measurement(duration, interval):
    meter = meter_skill.ElectricalMeter(
        "COM54", serial_connection=FakeSerial([])
    )

    with pytest.raises(QaSkillError):
        meter_skill.average_current(
            meter, duration, sample_interval_s=interval
        )


def test_interval_statistics_include_mean_minimum_maximum_and_count(
    monkeypatch,
):
    clock = FakeClock()
    monkeypatch.setattr(meter_skill.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(meter_skill.time, "sleep", clock.sleep)

    class SequenceMeter:
        port = "COM54"

        def __init__(self):
            self.values = iter([3.0, 5.0, 4.0])

        def read(self, quantity):
            assert quantity == "current"
            return meter_skill.MeterReading(next(self.values), "A")

    result = meter_skill.average_current(
        SequenceMeter(), 1.0, sample_interval_s=0.5
    )

    assert result == meter_skill.MeterStatistics(
        average=4.0, minimum=3.0, maximum=5.0, sample_count=3,
        duration_s=1.0, unit="A",
    )


def test_voltage_extrema_api_reports_extrema_and_average(monkeypatch):
    clock = FakeClock()
    monkeypatch.setattr(meter_skill.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(meter_skill.time, "sleep", clock.sleep)

    class SequenceMeter:
        port = "COM54"

        def __init__(self):
            self.values = iter([12.1, 11.8, 12.3])

        def read(self, quantity):
            assert quantity == "voltage"
            return meter_skill.MeterReading(next(self.values), "V")

    stats = meter_skill.voltage_extrema(
        SequenceMeter(), 1.0, sample_interval_s=0.5
    )
    assert (stats.minimum, stats.maximum, stats.average) == pytest.approx(
        (11.8, 12.3, 12.0666666667)
    )
    assert stats.unit == "V"


@pytest.mark.parametrize(
    "api,quantity,unit,values",
    [
        (meter_skill.average_voltage, "voltage", "V", [2.0, 3.0, 4.0]),
        (meter_skill.current_extrema, "current", "A", [0.1, 0.3, 0.2]),
    ],
)
def test_remaining_interval_apis_return_statistics(
    monkeypatch, api, quantity, unit, values,
):
    clock = FakeClock()
    monkeypatch.setattr(meter_skill.time, "monotonic", clock.monotonic)
    monkeypatch.setattr(meter_skill.time, "sleep", clock.sleep)

    class SequenceMeter:
        port = "COM54"

        def __init__(self):
            self.values = iter(values)

        def read(self, requested_quantity):
            assert requested_quantity == quantity
            return meter_skill.MeterReading(next(self.values), unit)

    stats = api(SequenceMeter(), 1.0, sample_interval_s=0.5)

    assert stats.sample_count == 3
    assert stats.minimum == min(values)
    assert stats.maximum == max(values)
    assert stats.average == pytest.approx(sum(values) / len(values))
    assert stats.unit == unit


def test_meter_session_closes_connection():
    connection = FakeSerial([])
    meter = meter_skill.ElectricalMeter("COM54", serial_connection=connection)

    meter.close()

    assert connection.closed


def test_platform_com_port_is_read_from_standard_runner_params(
    tmp_path, monkeypatch,
):
    params_file = tmp_path / "qa_runtime_params.json"
    params_file.write_text(
        json.dumps({"params": {"meterComPort": "COM54"}}), encoding="utf-8"
    )
    monkeypatch.delenv("QA_METER_COM_PORT", raising=False)
    monkeypatch.setenv("QA_PARAMS_FILE", str(params_file))
    monkeypatch.delenv("QA_PARAMS", raising=False)

    assert runtime_params.read_meter_com_port() == "COM54"


def test_direct_platform_com_port_takes_precedence(tmp_path, monkeypatch):
    params_file = tmp_path / "qa_runtime_params.json"
    params_file.write_text(
        json.dumps({"params": {"meterComPort": "COM9"}}), encoding="utf-8"
    )
    monkeypatch.setenv("QA_METER_COM_PORT", " COM54 ")
    monkeypatch.setenv("QA_PARAMS_FILE", str(params_file))

    assert runtime_params.read_meter_com_port() == "COM54"


def test_missing_platform_com_port_is_not_guessed(monkeypatch):
    monkeypatch.delenv("QA_METER_COM_PORT", raising=False)
    monkeypatch.delenv("QA_PARAMS_FILE", raising=False)
    monkeypatch.delenv("QA_PARAMS", raising=False)

    with pytest.raises(ValueError, match="params.meterComPort"):
        runtime_params.read_meter_com_port()


def test_runner_maps_meter_parameter_to_dedicated_environment_variable():
    import automation_runner

    env = automation_runner.task_env(
        {"params": {"meterComPort": "COM54"}}, "", "test-commit"
    )

    assert env["QA_METER_COM_PORT"] == "COM54"
    assert '"meterComPort": "COM54"' in env["QA_PARAMS"]
