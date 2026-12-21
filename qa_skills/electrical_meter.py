"""Read-only SUI-201 electrical meter actions over a serial port.

Author: Kawhi.He.
"""

import math
import re
import threading
import time
from dataclasses import dataclass
from typing import Optional, Protocol

from .errors import QaSkillError

__all__ = [
    "MeterReading", "MeterStatistics", "MeterSnapshot", "ElectricalMeter",
    "read_current",
    "average_current", "current_extrema", "read_voltage",
    "average_voltage", "voltage_extrema",
]


class _SerialConnection(Protocol):
    """Describe the serial methods required by the read-only meter Skill."""

    def reset_input_buffer(self) -> None: ...

    def write(self, payload: bytes) -> int: ...

    def readline(self) -> bytes: ...

    def close(self) -> None: ...


@dataclass(frozen=True)
class MeterReading:
    """One validated scalar meter reading.

    Args:
        value: Finite measured numeric value.
        unit: Unit label, either A or V.
    Returns:
        An immutable measurement value and unit.
    Author: Kawhi.He.
    """

    value: float
    unit: str


@dataclass(frozen=True)
class MeterSnapshot:
    """One complete SUI-201 debug response.

    Args:
        voltage_v: Voltage in volts.
        current_a: Current in amperes.
        power_w: Power in watts.
        energy_wh: Accumulated energy in watt-hours.
        raw: Original response text returned by the instrument.
    Returns:
        An immutable parsed meter snapshot.
    Author: Kawhi.He.
    """

    voltage_v: float
    current_a: float
    power_w: float
    energy_wh: float
    raw: str


@dataclass(frozen=True)
class MeterStatistics:
    """Statistics collected from periodic samples during a time window.

    Args:
        average: Arithmetic mean of collected samples.
        minimum: Smallest collected sample.
        maximum: Largest collected sample.
        sample_count: Number of successful samples in the window.
        duration_s: Requested sampling window in seconds.
        unit: Unit label, either A or V.
    Returns:
        Immutable average/minimum/maximum values and sample metadata.
    Author: Kawhi.He.
    """

    average: float
    minimum: float
    maximum: float
    sample_count: int
    duration_s: float
    unit: str


class ElectricalMeter:
    """Own a serial connection and issue the documented SUI-201 query.

    Args:
        port: Platform-provided serial port name, for example COM54.
        baudrate: Serial baud rate configured for the instrument.
        timeout_s: Per-query serial read timeout in seconds.
        serial_connection: Optional already-open serial-like object for tests.
    Returns:
        A meter session. The caller owns and must close the session.
    Author: Kawhi.He.
    """

    def __init__(
        self,
        port: str,
        *,
        baudrate: int = 9600,
        timeout_s: float = 1.0,
        serial_connection: Optional[_SerialConnection] = None,
    ) -> None:
        self.port = _validate_port(port)
        self.baudrate = _validate_baudrate(baudrate)
        self.timeout_s = _validate_positive(timeout_s, "timeout_s")
        self._lock = threading.Lock()
        if serial_connection is None:
            try:
                import serial

                serial_connection = serial.Serial(
                    port=self.port,
                    baudrate=self.baudrate,
                    timeout=self.timeout_s,
                    write_timeout=self.timeout_s,
                )
            except Exception as exc:
                raise QaSkillError(
                    self.port, "open", f"could not open serial meter: {exc}"
                ) from exc
        self._serial = serial_connection

    def close(self) -> None:
        """Close the owned serial connection.

        Args:
            None.
        Returns:
            None. Raises QaSkillError if the serial connection cannot close.
        Author: Kawhi.He.
        """
        try:
            self._serial.close()
        except Exception as exc:
            raise QaSkillError(
                self.port, "close", f"could not close serial meter: {exc}"
            ) from exc

    def read_snapshot(self) -> MeterSnapshot:
        """Send the documented debug command and parse all returned values.

        Args:
            None.
        Returns:
            Voltage, current, power, and energy from one response line.
        Author: Kawhi.He.
        """
        action = "read_snapshot"
        command = b">>GetVal"
        try:
            with self._lock:
                self._serial.reset_input_buffer()
                self._serial.write(command)
                response = self._serial.readline()
            if not response:
                raise TimeoutError(
                    f"no response before serial timeout ({self.timeout_s}s)"
                )
            text = response.decode("ascii").strip()
            return _parse_snapshot(text)
        except Exception as exc:
            raise QaSkillError(
                self.port, action,
                f"command={command!r}; "
                f"response={locals().get('response', b'')!r}; {exc}",
            ) from exc

    def read(self, quantity: str) -> MeterReading:
        """Read one scalar measurement extracted from a snapshot.

        Args:
            quantity: Measurement type, current or voltage.
        Returns:
            A validated measurement, with A or V as its unit.
        Author: Kawhi.He.
        """
        snapshot = self.read_snapshot()
        if quantity == "current":
            return MeterReading(snapshot.current_a, "A")
        if quantity == "voltage":
            return MeterReading(snapshot.voltage_v, "V")
        raise QaSkillError(
            self.port, f"read_{quantity}",
            "quantity must be 'current' or 'voltage'",
        )


def read_current(meter: ElectricalMeter) -> MeterReading:
    """Read one instantaneous current sample in amperes.

    Args:
        meter: Open ElectricalMeter fixture/session.
    Returns:
        A MeterReading whose unit is A.
    Author: Kawhi.He.
    """
    return meter.read("current")


def read_voltage(meter: ElectricalMeter) -> MeterReading:
    """Read one instantaneous voltage sample in volts.

    Args:
        meter: Open ElectricalMeter fixture/session.
    Returns:
        A MeterReading whose unit is V.
    Author: Kawhi.He.
    """
    return meter.read("voltage")


def average_current(
    meter: ElectricalMeter,
    duration_s: float,
    *,
    sample_interval_s: float = 0.1,
) -> MeterStatistics:
    """Collect current samples and calculate arithmetic mean/minimum/maximum.

    Args:
        meter: Open ElectricalMeter fixture/session.
        duration_s: Sampling window in seconds; must be finite and positive.
        sample_interval_s: Delay between samples in seconds; must be positive.
    Returns:
        Current statistics in amperes, including all successfully read samples.
    Author: Kawhi.He.
    """
    return _statistics(
        meter, "current", duration_s, sample_interval_s=sample_interval_s
    )


def average_voltage(
    meter: ElectricalMeter,
    duration_s: float,
    *,
    sample_interval_s: float = 0.1,
) -> MeterStatistics:
    """Collect voltage samples and calculate arithmetic mean/minimum/maximum.

    Args:
        meter: Open ElectricalMeter fixture/session.
        duration_s: Sampling window in seconds; must be finite and positive.
        sample_interval_s: Delay between samples in seconds; must be positive.
    Returns:
        Voltage statistics in volts, including all successfully read samples.
    Author: Kawhi.He.
    """
    return _statistics(
        meter, "voltage", duration_s, sample_interval_s=sample_interval_s
    )


def current_extrema(
    meter: ElectricalMeter,
    duration_s: float,
    *,
    sample_interval_s: float = 0.1,
) -> MeterStatistics:
    """Collect current samples and return their extrema and mean.

    Args:
        meter: Open ElectricalMeter fixture/session.
        duration_s: Sampling window in seconds; must be finite and positive.
        sample_interval_s: Delay between samples in seconds; must be positive.
    Returns:
        Current statistics in amperes. Use minimum and maximum for extrema.
    Author: Kawhi.He.
    """
    return _statistics(
        meter, "current", duration_s, sample_interval_s=sample_interval_s
    )


def voltage_extrema(
    meter: ElectricalMeter,
    duration_s: float,
    *,
    sample_interval_s: float = 0.1,
) -> MeterStatistics:
    """Collect voltage samples and return their extrema and mean.

    Args:
        meter: Open ElectricalMeter fixture/session.
        duration_s: Sampling window in seconds; must be finite and positive.
        sample_interval_s: Delay between samples in seconds; must be positive.
    Returns:
        Voltage statistics in volts. Use minimum and maximum for extrema.
    Author: Kawhi.He.
    """
    return _statistics(
        meter, "voltage", duration_s, sample_interval_s=sample_interval_s
    )


def _statistics(
    meter: ElectricalMeter,
    quantity: str,
    duration_s: float,
    *,
    sample_interval_s: float,
) -> MeterStatistics:
    action = f"{quantity}_statistics"
    duration = _positive_or_error(meter, action, duration_s, "duration_s")
    interval = _positive_or_error(
        meter, action, sample_interval_s, "sample_interval_s"
    )
    samples = []
    started = time.monotonic()
    deadline = started + duration
    while True:
        samples.append(meter.read(quantity).value)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        time.sleep(min(interval, remaining))
    return MeterStatistics(
        average=sum(samples) / len(samples),
        minimum=min(samples),
        maximum=max(samples),
        sample_count=len(samples),
        duration_s=duration,
        unit="A" if quantity == "current" else "V",
    )


def _positive_or_error(
    meter: ElectricalMeter, action: str, value: float, name: str,
) -> float:
    try:
        return _validate_positive(value, name)
    except ValueError as exc:
        raise QaSkillError(meter.port, action, str(exc)) from exc


def _validate_positive(value: float, name: str) -> float:
    if (
        isinstance(value, bool) or not isinstance(value, (int, float))
        or not math.isfinite(value) or value <= 0
    ):
        raise ValueError(f"{name} must be a finite positive number of seconds")
    return float(value)


def _validate_port(port: str) -> str:
    if not isinstance(port, str) or not port.strip():
        raise QaSkillError(
            "electrical meter", "validate",
            "port must be a non-empty string",
        )
    return port.strip()


def _validate_baudrate(baudrate: int) -> int:
    if (
        isinstance(baudrate, bool) or not isinstance(baudrate, int)
        or baudrate <= 0
    ):
        raise QaSkillError(
            "electrical meter", "validate",
            "baudrate must be a positive integer",
        )
    return baudrate


def _parse_snapshot(text: str) -> MeterSnapshot:
    """Parse all four labeled values from the documented response line.

    Args:
        text: ASCII line containing V, I, P, and W labels with units.
    Returns:
        A validated MeterSnapshot.
    Raises:
        ValueError: A label, numeric value, or unit is missing/invalid.
    Author: Kawhi.He.
    """
    number = r"([-+]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][-+]?\d+)?)"
    patterns = {
        "voltage_v": rf"\bV:\s*{number}\s*V\b",
        "current_a": rf"\bI:\s*{number}\s*A\b",
        "power_w": rf"\bP:\s*{number}\s*W\b",
        "energy_wh": rf"\bW:\s*{number}\s*Wh\b",
    }
    values = {}
    for field, pattern in patterns.items():
        match = re.search(pattern, text, re.IGNORECASE)
        if match is None:
            raise ValueError(f"missing or malformed {field} in response")
        value = float(match.group(1))
        if not math.isfinite(value):
            raise ValueError(f"{field} must be finite")
        values[field] = value
    return MeterSnapshot(**values, raw=text)
