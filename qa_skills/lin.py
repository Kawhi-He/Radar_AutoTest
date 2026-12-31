"""Business-level LIN actions using the existing FCT transport.

Author: Kawhi.He.
"""

import logging
import math
import time
from contextlib import contextmanager, nullcontext
from dataclasses import dataclass
from typing import Optional

from GenaraApi import GeneralMethods as _driver

from .errors import QaSkillError
from .diagnostic import exchange

logger = logging.getLogger(__name__)

__all__ = [
    "LinReading", "exchange", "read_sn", "read_software_version",
    "read_hardware_version", "enter_customer_mode", "enter_fct_mode",
    "send_frame", "read_frame", "exchange_frame", "keep_active",
]


@dataclass(frozen=True)
class LinReading:
    """Immutable diagnostic reading; never contains LIN framing or padding.

    Args:
        did: Numeric identifier of the reading, not a byte-order instruction.
        data: Complete, unmodified value bytes.
        payload: Complete UDS response, including the response service and DID.
        text: Leading printable ASCII run, or None if no such prefix exists.
    Returns:
        An immutable reading. Use data, not text, for binary equality checks.
    Author: Kawhi.He.
    """

    did: int
    data: bytes
    payload: bytes
    text: Optional[str]


def _identity(lin_bus: object) -> str:
    """Identify the fixture device for diagnostics.

    Args:
        lin_bus: Existing LIN session containing device and channel details.
    Returns:
        Device display name, with placeholders for unavailable details.
    Author: Kawhi.He.
    """
    device = getattr(lin_bus, "device", None)
    return (
        f"UTA0504[index={getattr(device, 'device_index', '?')},"
        f"LIN={getattr(lin_bus, 'lin_channel', '?')}]"
    )


def _exchange(
    lin_bus: object, *, action: str, command: str, expected: str,
    nad: int, timeout_s: float, raw_frame: bool = True,
) -> bytes:
    """Validate inputs and reuse the legacy transport.

    Args:
        lin_bus: Existing LIN session used for the exchange.
        action: Action name included in diagnostics.
        command: Hexadecimal diagnostic request.
        expected: Expected hexadecimal response prefix.
        nad: Integer node address.
        timeout_s: Cooperative exchange budget in seconds.
        raw_frame: Whether the command includes raw LIN framing.
    Returns:
        Complete response bytes, or raises QaSkillError on failure.
    Author: Kawhi.He.
    """
    device = _identity(lin_bus)
    started = time.monotonic()
    try:
        _validate_inputs(lin_bus, action, nad, timeout_s)
        lin_bus.require_healthy()
        result = _driver.lin_uds_send_and_receive(
            lin_bus, step_desc=action, cmd_hex=command,
            expected_response=expected, nad=nad, raw_frame=raw_frame,
            timeout_s=timeout_s,
        )
        if not isinstance(result, bytes) or not result:
            raise ValueError(
                "expected a complete matching diagnostic response; "
                "actual=no complete response or unexpected response "
                "(see LIN Receive log)"
            )
        return result
    except Exception as exc:
        elapsed_s = time.monotonic() - started
        raise QaSkillError(
            device, action,
            f"{exc}; elapsed_s={elapsed_s:.3f}; timeout_s={timeout_s!r}",
        ) from exc


def _validate_inputs(
    lin_bus: object, action: str, nad: int, timeout_s: float,
) -> None:
    """Reject invalid addressing or budgets before hardware access.

    Args:
        lin_bus: Existing LIN session used to identify failures.
        action: Action name included in diagnostics.
        nad: Integer node address in 0..255.
        timeout_s: Finite positive exchange budget in seconds.
    Returns:
        None on success; raises QaSkillError for invalid inputs.
    Author: Kawhi.He.
    """
    try:
        if (
            isinstance(nad, bool) or not isinstance(nad, int)
            or not 0 <= nad <= 255
        ):
            raise ValueError("nad must be an integer in 0..255")
        if (
            isinstance(timeout_s, bool)
            or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s) or timeout_s <= 0
        ):
            raise ValueError(
                "timeout_s must be a finite positive number of seconds"
            )
    except Exception as exc:
        raise QaSkillError(_identity(lin_bus), action, str(exc)) from exc


def _validate_frame_id(frame_id: int) -> None:
    """Validate a six-bit LIN frame identifier.

    Args:
        frame_id: LIN frame ID before PID parity bits are added.
    Returns:
        None on success; raises ValueError for invalid identifiers.
    Author: Kawhi.He.
    """
    if type(frame_id) is not int or not 0 <= frame_id <= 0x3F:
        raise ValueError("frame_id must be an integer in 0..63")


def send_frame(
    lin_bus: object, frame_id: int, data: bytes, *,
    enhanced_checksum: bool = False,
) -> None:
    """Send one ordinary LIN frame through the framework-owned session.

    Args:
        lin_bus: Existing framework-owned LIN session.
        frame_id: Six-bit frame ID (0..63), not the parity-protected PID.
        data: LIN payload bytes, with a length from 1 through 8.
        enhanced_checksum: Whether to request enhanced checksum; default False.
    Returns:
        None after the native write succeeds; this does not prove ECU response.
        Raises QaSkillError for invalid input, session or transport failures.
    Author: Kawhi.He.
    """
    action = "send_frame"
    try:
        _validate_frame_id(frame_id)
        if not isinstance(data, bytes) or not 1 <= len(data) <= 8:
            raise ValueError("data must be bytes with length 1..8")
        if type(enhanced_checksum) is not bool:
            raise ValueError("enhanced_checksum must be a boolean")
        lin_bus.require_healthy()
        logger.info(
            "LIN ordinary TX frame_id=0x%02X data=%s checksum=%s",
            frame_id, data.hex(" ").upper(),
            "enhanced" if enhanced_checksum else "classic",
        )
        writer = getattr(lin_bus, "write_lin", None)
        if writer is None:
            lin_bus.device.lin_write(
                lin_bus.lin_channel, frame_id, data,
                enhanced_checksum=enhanced_checksum,
            )
        else:
            writer(frame_id, data, enhanced_checksum=enhanced_checksum)
    except Exception as exc:
        raise QaSkillError(_identity(lin_bus), action, str(exc)) from exc


def read_frame(
    lin_bus: object, frame_id: int, *, timeout_s: float = 1.0,
) -> bytes:
    """Poll for one ordinary LIN frame without retransmitting any request.

    Args:
        lin_bus: Existing framework-owned LIN session.
        frame_id: Six-bit LIN frame ID (0..63), not the protected PID.
        timeout_s: Finite positive cooperative receive budget in seconds.
    Returns:
        Received payload bytes, excluding PID and checksum.
        Raises QaSkillError when invalid, transport-failed or no frame arrives.
    Author: Kawhi.He.
    """
    action = "read_frame"
    started = time.monotonic()
    try:
        _validate_frame_id(frame_id)
        if (
            isinstance(timeout_s, bool)
            or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s) or timeout_s <= 0
        ):
            raise ValueError(
                "timeout_s must be a finite positive number of seconds"
            )
        lin_bus.require_healthy()
        deadline = started + timeout_s
        while time.monotonic() < deadline:
            try:
                reader = getattr(lin_bus, "read_lin", None)
                data = (
                    reader(frame_id) if reader is not None
                    else lin_bus.device.lin_read(lin_bus.lin_channel, frame_id)
                )
            except _driver.ToomossError as exc:
                if exc.operation != "LIN_EX_MasterRead" or exc.code != 0:
                    raise
                data = b""
            if time.monotonic() >= deadline:
                break
            if data:
                if not isinstance(data, bytes) or len(data) > 8:
                    raise ValueError(
                        "received LIN payload must contain 1..8 bytes"
                    )
                logger.info(
                    "LIN ordinary RX frame_id=0x%02X data=%s",
                    frame_id, data.hex(" ").upper(),
                )
                return data
            time.sleep(min(0.015, max(0.0, deadline - time.monotonic())))
        raise TimeoutError("no LIN frame received within timeout budget")
    except Exception as exc:
        elapsed_s = time.monotonic() - started
        raise QaSkillError(
            _identity(lin_bus), action,
            f"{exc}; elapsed_s={elapsed_s:.3f}; timeout_s={timeout_s!r}",
        ) from exc


def exchange_frame(
    lin_bus: object, tx_frame_id: int, tx_data: bytes, rx_frame_id: int, *,
    timeout_s: float = 1.0, enhanced_checksum: bool = False,
) -> bytes:
    """Send an ordinary LIN frame and read its response without races.

    Args:
        lin_bus: Existing framework-owned LIN session.
        tx_frame_id: Six-bit transmit frame ID.
        tx_data: Transmit payload containing 1 through 8 bytes.
        rx_frame_id: Six-bit response frame ID reserved during the exchange.
        timeout_s: Finite positive receive budget in seconds.
        enhanced_checksum: Whether the transmit frame uses enhanced checksum.
    Returns:
        Received response payload bytes; raises QaSkillError on failure.
    Author: Kawhi.He.
    """
    try:
        _validate_frame_id(tx_frame_id)
        _validate_frame_id(rx_frame_id)
    except ValueError as exc:
        raise QaSkillError(
            _identity(lin_bus), "exchange_frame", str(exc)
        ) from exc
    if not isinstance(tx_data, bytes) or not 1 <= len(tx_data) <= 8:
        raise QaSkillError(
            _identity(lin_bus), "exchange_frame",
            "tx_data must be bytes with length 1..8",
        )
    if type(enhanced_checksum) is not bool:
        raise QaSkillError(
            _identity(lin_bus), "exchange_frame",
            "enhanced_checksum must be a boolean",
        )
    if (
        isinstance(timeout_s, bool)
        or not isinstance(timeout_s, (int, float))
        or not math.isfinite(timeout_s) or timeout_s <= 0
    ):
        raise QaSkillError(
            _identity(lin_bus), "exchange_frame",
            "timeout_s must be a finite positive number",
        )
    transaction_factory = getattr(lin_bus, "lin_frame_transaction", None)
    transaction = (
        transaction_factory((rx_frame_id,))
        if transaction_factory is not None else nullcontext()
    )
    with transaction:
        send_frame(
            lin_bus, tx_frame_id, tx_data,
            enhanced_checksum=enhanced_checksum,
        )
        return read_frame(lin_bus, rx_frame_id, timeout_s=timeout_s)


@contextmanager
def keep_active(
    lin_bus: object, frames, *, interval_s: float = None,
    cycle_interval_s: float = None,
):
    """Send a repeating activation schedule while the caller runs a test.

    Args:
        lin_bus: Framework-owned LIN session.
        frames: Ordered write pairs (frame_id, payload), explicit write
            tuples ("write", frame_id, payload[, enhanced_checksum]), or
            read tuples ("read", frame_id). Read results are discarded.
            IDs 0x3C and 0x3D are reserved for diagnostic traffic.
        interval_s: Delay between successive operations; legacy behavior.
        cycle_interval_s: Start-to-start period for the entire frame schedule.
    Returns:
        A context in which the activation frames are sent by a background
        worker; the worker is stopped and joined on context exit.
    Raises:
        ValueError: For an invalid schedule or interval.
        RuntimeError: If a keepalive frame write fails.
    Author: Kawhi.He.
    """
    with lin_bus.keep_lin_active(
        frames, interval_s=interval_s,
        cycle_interval_s=cycle_interval_s,
    ):
        yield


def _read(
    lin_bus: object, *, action: str, did: int, length: int,
    nad: int, timeout_s: float, legacy_version: bool = False,
) -> LinReading:
    """Read and validate a fixed-length diagnostic value.

    Args:
        lin_bus: Existing LIN session used for the read.
        action: Action name included in diagnostics.
        did: Numeric data identifier to read.
        length: Required number of value bytes.
        nad: Integer node address.
        timeout_s: Cooperative exchange budget in seconds.
        legacy_version: Whether to use the legacy software-version format.
    Returns:
        Binary and text views as LinReading; raises QaSkillError on failure.
    Author: Kawhi.He.
    """
    _validate_inputs(lin_bus, action, nad, timeout_s)
    did_hex = f"{did >> 8:02X} {did & 255:02X}"
    command = (
        "03 22 F1 95" if legacy_version
        else f"{nad:02X} 03 22 {did_hex} FF FF FF"
    )
    response_size = length + 3
    header = (
        f"{nad:02X} 10 {response_size:02X}" if response_size > 6
        else f"{nad:02X} {response_size:02X}"
    )
    response = _exchange(
        lin_bus, action=action, command=command,
        expected=f"{header} 62 {did_hex}", nad=nad,
        timeout_s=timeout_s, raw_frame=not legacy_version,
    )
    prefix = b"\x62" + did.to_bytes(2, "big")
    if not response.startswith(prefix) or len(response) != response_size:
        raise QaSkillError(
            _identity(lin_bus), action,
            f"expected={prefix.hex(' ').upper()} + {length} data bytes; "
            f"actual={response.hex(' ').upper()} ({len(response)} bytes); "
            f"when=after diagnostic response validation",
        )
    data = response[3:]
    printable = bytearray()
    for value in data:
        if not 0x20 <= value <= 0x7E:
            break
        printable.append(value)
    reading = LinReading(
        did, data, response, printable.decode("ascii") or None
    )
    print(
        f"[Skill] {action}: DID=0x{did:04X}; data_bytes={len(data)}; "
        f"text={reading.text!r}"
    )
    return reading


def _set_mode(lin_bus: object, mode: str, nad: int, timeout_s: float) -> None:
    """Select an existing FCT mode command and verify its exact response.

    Args:
        lin_bus: Existing LIN session used for the mode command.
        mode: Mode selector; customer selects customer mode, otherwise FCT.
        nad: Integer node address.
        timeout_s: Cooperative exchange budget in seconds.
    Returns:
        None on success; raises QaSkillError on validation or exchange failure.
    Author: Kawhi.He.
    """
    action = f"enter_{mode}_mode"
    _validate_inputs(lin_bus, action, nad, timeout_s)
    if mode == "customer":
        command = f"{nad:02X} 02 10 01 FF FF FF FF"
        expected = b"\x50\x01"
    else:
        command = f"{nad:02X} 06 10 62 52 24 64 59"
        expected = b"\x50\x62"
    response = _exchange(
        lin_bus, action=action, command=command,
        expected=f"{nad:02X} 02 {expected.hex(' ')}",
        nad=nad, timeout_s=timeout_s,
    )
    if response != expected:
        raise QaSkillError(
            _identity(lin_bus), action,
            f"expected={expected.hex(' ')}; actual={response.hex(' ')}; "
            f"when=mode verification",
        )


def enter_customer_mode(
    lin_bus: object, *, nad: int = 0x6F, timeout_s: float = 3.0,
) -> None:
    """Enter customer mode, without changing SN or controlling power.

    Args:
        lin_bus: Existing function-scoped lin_bus fixture (DeviceSession).
        nad: Integer node address, default 111.
        timeout_s: Cooperative exchange budget in seconds, default 3.0.
    Returns:
        None on success. Raises QaSkillError on invalid input or failed action.
    Author: Kawhi.He.
    """
    _set_mode(lin_bus, "customer", nad, timeout_s)


def enter_fct_mode(
    lin_bus: object, *, nad: int = 0x6F, timeout_s: float = 3.0,
) -> None:
    """Enter FCT mode using the existing valid-entry action; never write SN.

    Args:
        lin_bus: Existing function-scoped lin_bus fixture (DeviceSession).
        nad: Integer node address, default 111.
        timeout_s: Cooperative exchange budget in seconds, default 3.0.
    Returns:
        None on success. Raises QaSkillError on invalid input or failed action.
    Author: Kawhi.He.
    """
    _set_mode(lin_bus, "fct", nad, timeout_s)


def read_sn(
    lin_bus: object, *, nad: int = 0x6F, timeout_s: float = 3.0,
) -> LinReading:
    """Read exactly 23 SN bytes without switching modes or writing the device.

    Args:
        lin_bus: Existing function-scoped lin_bus fixture (DeviceSession).
        nad: Integer node address, default 111.
        timeout_s: Cooperative exchange budget in seconds, default 3.0.
    Returns:
        LinReading for F100, or raises QaSkillError on failure.
    Author: Kawhi.He.
    """
    return _read(
        lin_bus, action="read_sn", did=0xF100, length=23,
        nad=nad, timeout_s=timeout_s,
    )


def read_software_version(
    lin_bus: object, *, nad: int = 0x6F, timeout_s: float = 3.0,
) -> LinReading:
    """Read 64 software-version bytes using the proven 003 transport format.

    Args:
        lin_bus: Existing function-scoped lin_bus fixture (DeviceSession).
        nad: Integer node address, default 111.
        timeout_s: Cooperative exchange budget in seconds, default 3.0.
    Returns:
        LinReading for F195, or raises QaSkillError on failure.
    Author: Kawhi.He.
    """
    return _read(
        lin_bus, action="read_software_version", did=0xF195, length=64,
        nad=nad, timeout_s=timeout_s, legacy_version=True,
    )


def read_hardware_version(
    lin_bus: object, *, nad: int = 0x6F, timeout_s: float = 3.0,
) -> LinReading:
    """Read exactly 3 hardware-version bytes; caller selects FCT mode.

    Args:
        lin_bus: Existing function-scoped lin_bus fixture (DeviceSession).
        nad: Integer node address, default 111.
        timeout_s: Cooperative exchange budget in seconds, default 3.0.
    Returns:
        LinReading for F193, or raises QaSkillError on failure.
    Author: Kawhi.He.
    """
    return _read(
        lin_bus, action="read_hardware_version", did=0xF193, length=3,
        nad=nad, timeout_s=timeout_s,
    )
