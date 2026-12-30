"""Standard LIN diagnostic framing, separate from legacy radar formats.

Author: Kawhi.He.
"""

import logging
import math
import time
from contextlib import nullcontext

from GenaraApi.GeneralMethods import ToomossError

from .errors import QaSkillError

logger = logging.getLogger("GenaraApi.GeneralMethods")


def _validate(request, nad, timeout_s, allow_state_change):
    """Validate an exchange before I/O.

    Args: request: UDS bytes; nad: Address; timeout_s: Seconds;
        allow_state_change: Whether non-0x22 services are allowed.
    Returns: None, or raises ValueError.
    Author: Kawhi.He.
    """
    if not isinstance(request, bytes) or not 1 <= len(request) <= 4095:
        raise ValueError(
            "request must be bytes with length 1..4095 (UDS only)"
        )
    if type(nad) is not int or not 0 <= nad <= 255:
        raise ValueError("nad must be an integer in 0..255")
    if (isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s) or timeout_s <= 0):
        raise ValueError("timeout_s must be finite and positive, in seconds")
    if type(allow_state_change) is not bool:
        raise ValueError("allow_state_change must be a boolean")
    if request[0] != 0x22 and not allow_state_change:
        raise ValueError(
            "read-only policy rejects non-0x22 service "
            "(allow_state_change=False)"
        )


def _frames(request, nad):
    """Encode a complete UDS request as LIN diagnostic frames.

    Args: request: Validated UDS bytes; nad: Validated node address.
    Returns: Iterator of eight-byte frames including NAD and PCI, not PID.
    Author: Kawhi.He.
    """
    if len(request) <= 6:
        yield (bytes([nad, len(request)]) + request).ljust(8, b"\xFF")
        return
    yield (
        bytes([nad, 0x10 | (len(request) >> 8), len(request) & 255])
        + request[:5]
    )
    for sequence, offset in enumerate(range(5, len(request), 6), 1):
        yield (bytes([nad, 0x20 | (sequence & 15)])
               + request[offset:offset + 6]).ljust(8, b"\xFF")


def exchange(
    lin_bus: object, request: bytes, *, nad: int = 111,
    timeout_s: float = 3.0, allow_state_change: bool = True,
    wait_for_final_response: bool = False,
) -> bytes:
    """Send one LIN diagnostic request and optionally wait past NRC 0x78.

    Args:
        lin_bus: Existing framework-owned LIN session.
        request: Complete UDS bytes without PID, NAD, PCI or padding.
        nad: Node address in 0..255, default 111.
        timeout_s: Shared cooperative budget for drain, TX and RX in seconds.
        allow_state_change: Defaults to True; False permits only SID 0x22.
        wait_for_final_response: If True, keep polling response ID 0x3D after
            a matching NRC 0x78 without resending the original request.
    Returns:
        First complete UDS response, or the first non-0x78 response when
        wait_for_final_response is True.
        Raises QaSkillError for invalid inputs, transport errors or timeout.
        By default NRC 0x78 is returned unchanged.
    Author: Kawhi.He.
    """
    started = time.monotonic()
    sent = False
    try:
        _validate(request, nad, timeout_s, allow_state_change)
        if type(wait_for_final_response) is not bool:
            raise ValueError("wait_for_final_response must be a boolean")
        lin_bus.require_healthy()
        deadline = started + timeout_s

        def check_budget():
            if time.monotonic() >= deadline:
                raise TimeoutError(
                    "no complete response within cooperative budget"
                )

        lin_bus.drain_lin()
        check_budget()
        print(
            f"[LIN exchange] NAD={nad:02X}; "
            f"request={request.hex(' ').upper()}; "
            f"timeout_s={timeout_s}; attempts=1"
        )
        transmit_transaction = getattr(
            lin_bus, "lin_transmit_transaction", None
        )
        transaction = (
            transmit_transaction()
            if transmit_transaction is not None else nullcontext()
        )
        with transaction:
            for index, frame in enumerate(_frames(request, nad)):
                if index:
                    time.sleep(
                        min(0.01, max(0.0, deadline - time.monotonic()))
                    )
                check_budget()
                sent = True  # A failing native write can still have sent data.
                logger.info("LIN diagnostic TX 3C %s", frame.hex(" ").upper())
                writer = getattr(lin_bus, "write_lin", None)
                if writer is None:
                    lin_bus.device.lin_write(
                        lin_bus.lin_channel, 0x3C, frame
                    )
                else:
                    writer(0x3C, frame)
                check_budget()

        payload = bytearray()
        expected_length = None
        sequence = 1
        pending_count = 0
        result = None
        while True:
            check_budget()
            try:
                reader = getattr(lin_bus, "read_lin", None)
                frame = (
                    reader(0x3D) if reader is not None
                    else lin_bus.device.lin_read(lin_bus.lin_channel, 0x3D)
                )
            except ToomossError as exc:
                # Zero bytes means no frame yet, not a request retransmission.
                if exc.operation != "LIN_EX_MasterRead" or exc.code != 0:
                    raise
                frame = b""
            check_budget()
            if frame:
                logger.info("LIN diagnostic RX 3D %s", frame.hex(" ").upper())
                if frame[0] == nad:
                    if len(frame) != 8:
                        raise ValueError(
                            "diagnostic LIN frame must contain eight bytes"
                        )
                    pci = frame[1]
                    if 1 <= pci <= 6 and expected_length is None:
                        result = frame[2:2 + pci]
                    elif pci & 0xF0 == 0x10 and expected_length is None:
                        expected_length = ((pci & 15) << 8) | frame[2]
                        if expected_length <= 6:
                            raise ValueError(
                                "invalid diagnostic first-frame length"
                            )
                        payload.extend(frame[3:])
                    elif (expected_length is not None
                          and pci == (0x20 | sequence)):
                        payload.extend(frame[2:])
                        sequence = (sequence + 1) & 15
                        if len(payload) >= expected_length:
                            result = bytes(payload[:expected_length])
                    else:
                        raise ValueError(
                            "invalid diagnostic PCI or "
                            "consecutive-frame sequence"
                        )

                    if result is not None:
                        is_response_pending = (
                            len(result) == 3
                            and result[0] == 0x7F
                            and result[1] == request[0]
                            and result[2] == 0x78
                        )
                        if wait_for_final_response and is_response_pending:
                            pending_count += 1
                            logger.info(
                                "LIN diagnostic NRC 0x78; continuing RX "
                                "polling without retransmitting request "
                                "(pending=%d)",
                                pending_count,
                            )
                            print(
                                "[LIN exchange] NRC 78 response pending; "
                                "polling for final response without "
                                "resending request"
                            )
                            result = None
                            payload.clear()
                            expected_length = None
                            sequence = 1
                        else:
                            break
            time.sleep(min(0.015, max(0.0, deadline - time.monotonic())))
        print(f"[LIN exchange] response={result.hex(' ').upper()}; "
              f"elapsed_s={time.monotonic() - started:.6f}")
        return result
    except Exception as exc:
        raise QaSkillError(
            "UTA0504/LIN", "exchange",
            f"{exc}; request_may_have_been_sent={sent}; "
            f"elapsed_s={time.monotonic() - started:.6f}; "
            f"timeout_s={timeout_s!r}; "
            "no automatic request retry; device state may be uncertain",
        ) from exc
