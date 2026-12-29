"""Windows interface for Toomoss UTA0504 USB2CANFD & LIN adapters.

Bus channels are zero-based. Native failures raise ToomossError with the SDK
return code.
"""

import binascii
import csv
import ctypes
import logging
import math
import os
import platform
import re
import time
from contextlib import nullcontext
from dataclasses import dataclass
from pathlib import Path
from time import perf_counter
from typing import Optional, Tuple


logger = logging.getLogger(__name__)


class ToomossError(RuntimeError):
    def __init__(self, operation, code):
        self.operation = operation
        self.code = code
        super().__init__(f"{operation} failed (SDK return code: {code})")


def lin_uds_send_and_check(
    lin_bus, *, step_desc: str, cmd_hex: str, expected_response: str,
    nad: int = 0x6F, send_desc: str = "", response_desc: str = "",
    raw_frame: bool = False, timeout_s: Optional[float] = None,
) -> bool:
    """Send a LIN UDS command and log the raw frames and verification result."""
    return lin_uds_send_and_receive(
        lin_bus, step_desc=step_desc, cmd_hex=cmd_hex,
        expected_response=expected_response, nad=nad, send_desc=send_desc,
        response_desc=response_desc, raw_frame=raw_frame, timeout_s=timeout_s,
    ) is not None


def lin_uds_send_and_receive(
    lin_bus, *, step_desc: str, cmd_hex: str, expected_response: str,
    nad: int = 0x6F, send_desc: str = "", response_desc: str = "",
    raw_frame: bool = False, timeout_s: Optional[float] = None,
) -> Optional[bytes]:
    """Log and verify a LIN exchange, returning its complete UDS payload on success."""
    command = bytes.fromhex("".join(cmd_hex.split()))
    expected = bytes.fromhex("".join(expected_response.split()))
    if raw_frame and (len(command) != 8 or command[0] != nad):
        raise ValueError("Raw LIN frame must contain eight bytes and start with the configured NAD")
    if not raw_frame and command[:1] == bytes([nad]):
        command = command[1:]
    if not command or not expected:
        raise ValueError("LIN UDS command and expected response must not be empty")

    started = perf_counter()
    print(f"\nStep: {step_desc}")
    print(f"  Expected response prefix (raw LIN): {expected_response}")
    budget = (
        "legacy: up to 2 attempts, 1.2 s response window each"
        if timeout_s is None else f"{timeout_s} s shared cooperative budget"
    )
    print(f"  Timeout: {budget}; native DLL calls are not preemptible")
    sent_frame = command.hex(" ").upper() if raw_frame else f"{nad:02X} {command.hex(' ').upper()}"
    print(f"\nLIN Send: 3C {sent_frame}")
    if send_desc:
        print(f"  ({send_desc})")
    print(f"  [Config] Request ID: 0x3C, Response ID: 0x3D, NAD: 0x{nad:02X}")

    response = _lin_uds_exchange(
        lin_bus, command, nad, raw_frame=raw_frame, timeout_s=timeout_s,
    )
    if response is None:
        print("\nLIN Receive: NO COMPLETE RESPONSE")
    else:
        raw, payload = response
        for offset in range(0, len(raw), 8):
            label = "\nLIN Receive: " if offset == 0 else "             "
            print(label + raw[offset:offset + 8].hex(" ").upper())
        print(f"  Length: {len(raw)} bytes")
        print(f"  UDS Receive: {payload.hex(' ').upper()}")
        if payload.startswith(b"\x62\xF1\x95"):
            print(f"  UDS Response: RSID=62 DATA={payload[1:].hex(' ').upper()}")
            version = re.match(rb"[ -~]+", payload[3:])
            print(f"  [Payload] {version.group().decode('ascii') if version else '(no ASCII version)'}")
        elif payload.startswith(b"\x62\xF1\x00"):
            sn = payload[3:]
            print(f"  UDS Response: RSID=62 DATA={payload[1:].hex(' ').upper()}")
            print(f"  [SN HEX] {sn.hex(' ').upper()}")
            sn_text = sn.decode("ascii") if all(0x20 <= byte <= 0x7E for byte in sn) else repr(sn)
            print(f"  [SN] {sn_text}")

    passed = response is not None and response[0].startswith(expected)
    print("\nVerify: [OK] PASS" if passed else "\nVerify: [FAIL] FAIL")
    print(f"  Expected: {expected_response}")
    if response is None:
        print("  Result:   No complete LIN response")
        print("\n[Diagnostic Info]")
        print("  - Check hardware connection, LIN communication, device power and configuration")
    elif not passed:
        print("  Result:   LIN response does not match the expected bytes")
        actual = response[0]
        mismatch = next(
            (index for index, pair in enumerate(zip(actual, expected))
             if pair[0] != pair[1]), min(len(actual), len(expected)),
        )
        print(
            "  Failure reason: "
            f"expected raw prefix={expected.hex(' ').upper()}; "
            f"actual raw={actual.hex(' ').upper()}; "
            f"first mismatch byte index={mismatch}"
        )
    elif response_desc:
        print(f"  Result:   {response_desc}")
    print(f"  Exchange duration_s: {perf_counter() - started:.6f}")
    return response[1] if passed and response is not None else None


def _lin_uds_exchange(
    lin_bus, command: bytes, nad: int, *, raw_frame: bool = False,
    timeout_s: Optional[float] = None,
) -> Optional[Tuple[bytes, bytes]]:
    # Author: Kawhi.He. Omitted budgets preserve the legacy two-attempt timing.
    if timeout_s is not None and (
        isinstance(timeout_s, bool) or not isinstance(timeout_s, (int, float))
        or not math.isfinite(timeout_s) or timeout_s <= 0
    ):
        raise ValueError(
            "timeout_s must be a finite positive number of seconds"
        )
    total_deadline = (
        None if timeout_s is None else time.monotonic() + timeout_s
    )
    device = lin_bus.device
    channel = lin_bus.lin_channel
    for attempt in range(2):
        if total_deadline is not None and time.monotonic() >= total_deadline:
            break
        if attempt:
            lin_bus.drain_lin()
            if (
                total_deadline is not None
                and time.monotonic() >= total_deadline
            ):
                break
        logger.info("LIN diagnostic attempt %d/2; channel=%d NAD=0x%02X",
                attempt + 1, channel, nad)
        try:
            if raw_frame:
                transaction_factory = getattr(
                    lin_bus, "lin_transmit_transaction", None
                )
                transaction = (
                    transaction_factory()
                    if transaction_factory is not None else nullcontext()
                )
                with transaction:
                    _session_lin_write(
                        lin_bus, device, channel, 0x3C, command
                    )
            else:
                _write_lin_uds_command(lin_bus, device, channel, command)
        except ToomossError as exc:
            logger.warning("LIN request attempt %d failed: %s", attempt + 1, exc)
            continue

        deadline = time.monotonic() + 1.2
        if total_deadline is not None:
            deadline = min(deadline, total_deadline)
        raw = bytearray()
        payload = bytearray()
        expected_len = None
        next_sequence = 1
        read_error = None
        while time.monotonic() < deadline:
            try:
                frame = _session_lin_read(lin_bus, device, channel, 0x3D)
            except ToomossError as exc:
                read_error = exc
            else:
                if (
                    total_deadline is not None
                    and time.monotonic() >= total_deadline
                ):
                    break
                if len(frame) >= 2 and frame[0] == nad:
                    pci = frame[1]
                    if pci <= 0x0F:
                        return frame, frame[2:2 + pci]
                    if (pci & 0xF0) == 0x10 and len(frame) >= 4:
                        expected_len = ((pci & 0x0F) << 8) | frame[2]
                        raw = bytearray(frame)
                        payload = bytearray(frame[3:])
                        next_sequence = 1
                    elif expected_len is not None and pci == (0x20 | next_sequence):
                        raw.extend(frame)
                        payload.extend(frame[2:])
                        next_sequence = (next_sequence + 1) & 0x0F
                        if len(payload) >= expected_len:
                            return bytes(raw), bytes(payload[:expected_len])
            pause_s = 0.015
            if total_deadline is not None:
                pause_s = min(
                    pause_s, max(0.0, total_deadline - time.monotonic())
                )
            time.sleep(pause_s)

        if expected_len is not None:
            logger.warning("Incomplete LIN response: %d/%d UDS bytes; raw frames: %s",
                           len(payload), expected_len, raw.hex(" ").upper())
        elif read_error is not None:
            logger.warning("LIN response attempt %d timed out: %s", attempt + 1, read_error)
    return None


def _session_lin_write(lin_bus, device, channel, frame_id, data):
    writer = getattr(lin_bus, "write_lin", None)
    if writer is None:
        device.lin_write(channel, frame_id, data)
    else:
        writer(frame_id, data)


def _session_lin_read(lin_bus, device, channel, frame_id):
    reader = getattr(lin_bus, "read_lin", None)
    if reader is None:
        return device.lin_read(channel, frame_id)
    return reader(frame_id)


def _write_lin_uds_command(lin_bus, device, channel: int, command: bytes) -> None:
    # The radar's working request format uses 0x7F before the single-frame command.
    transaction_factory = getattr(lin_bus, "lin_transmit_transaction", None)
    transaction = (
        transaction_factory()
        if transaction_factory is not None else nullcontext()
    )
    with transaction:
        if len(command) <= 7:
            _session_lin_write(
                lin_bus, device, channel, 0x3C,
                (b"\x7F" + command).ljust(8, b"\xFF"),
            )
            return
        length = len(command)
        first_frame = bytes(
            [0xF0 | ((length >> 8) & 0x0F), length & 0xFF]
        ) + command[:6]
        _session_lin_write(lin_bus, device, channel, 0x3C, first_frame)
        for sequence, offset in enumerate(range(6, length, 7), 1):
            time.sleep(0.01)
            frame = bytes([0x20 | (sequence & 0x0F)]) + command[offset:offset + 7]
            _session_lin_write(
                lin_bus, device, channel, 0x3C, frame.ljust(8, b"\xFF")
            )


class _DeviceInfo(ctypes.Structure):
    _fields_ = [("FirmwareName", ctypes.c_char * 32),
                ("BuildDate", ctypes.c_char * 32),
                ("HardwareVersion", ctypes.c_uint),
                ("FirmwareVersion", ctypes.c_uint),
                ("SerialNumber", ctypes.c_uint * 3),
                ("Functions", ctypes.c_uint)]


class _CANMessage(ctypes.Structure):
    _fields_ = [("ID", ctypes.c_uint), ("TimeStamp", ctypes.c_uint),
                ("RemoteFlag", ctypes.c_ubyte), ("ExternFlag", ctypes.c_ubyte),
                ("DataLen", ctypes.c_ubyte), ("Data", ctypes.c_ubyte * 8),
                ("TimeStampHigh", ctypes.c_ubyte)]


class _CANFilter(ctypes.Structure):
    _fields_ = [("Enable", ctypes.c_ubyte), ("FilterIndex", ctypes.c_ubyte),
                ("FilterMode", ctypes.c_ubyte), ("ExtFrame", ctypes.c_ubyte),
                ("ID_Std_Ext", ctypes.c_uint), ("ID_IDE", ctypes.c_uint),
                ("ID_RTR", ctypes.c_uint), ("MASK_Std_Ext", ctypes.c_uint),
                ("MASK_IDE", ctypes.c_uint), ("MASK_RTR", ctypes.c_uint)]


class _CANFDMessage(ctypes.Structure):
    _fields_ = [("ID", ctypes.c_uint), ("DLC", ctypes.c_ubyte),
                ("Flags", ctypes.c_ubyte), ("Reserved", ctypes.c_ubyte),
                ("TimeStampHigh", ctypes.c_ubyte), ("TimeStamp", ctypes.c_uint),
                ("Data", ctypes.c_ubyte * 64)]


class _PWMConfig(ctypes.Structure):
    _fields_ = [("Prescaler", ctypes.c_ushort * 8),
                ("Precision", ctypes.c_ushort * 8),
                ("Pulse", ctypes.c_ushort * 8),
                ("Phase", ctypes.c_ushort * 8),
                ("Polarity", ctypes.c_ubyte * 8),
                ("ChannelMask", ctypes.c_ubyte)]


class _PWMCapture(ctypes.Structure):
    _fields_ = [("LowValue", ctypes.c_ushort), ("HighValue", ctypes.c_ushort)]


class _LINMessage(ctypes.Structure):
    _fields_ = [("Timestamp", ctypes.c_uint), ("MsgType", ctypes.c_ubyte),
                ("CheckType", ctypes.c_ubyte), ("DataLen", ctypes.c_ubyte),
                ("Sync", ctypes.c_ubyte), ("PID", ctypes.c_ubyte),
                ("Data", ctypes.c_ubyte * 8), ("Check", ctypes.c_ubyte),
                ("BreakBits", ctypes.c_ubyte), ("Reserve1", ctypes.c_ubyte)]


class _LINUDSAddress(ctypes.Structure):
    _fields_ = [("ReqID", ctypes.c_ubyte), ("ResID", ctypes.c_ubyte),
                ("NAD", ctypes.c_ubyte), ("CheckType", ctypes.c_ubyte),
                ("STmin", ctypes.c_ubyte)]


@dataclass(frozen=True)
class CANFrame:
    arbitration_id: int
    data: bytes = b""
    extended: bool = False
    remote: bool = False
    fd: bool = False
    bitrate_switch: bool = False
    timestamp: int = 0
    flags: int = 0


_FD_LENGTHS = (0, 1, 2, 3, 4, 5, 6, 7, 8, 12, 16, 20, 24, 32, 48, 64)
_IDE = 0x80000000
_RTR = 0x40000000
_FDF = 0x04
_BRS = 0x01


def _channel(channel, maximum=255):
    if not isinstance(channel, int) or not 0 <= channel <= maximum:
        raise ValueError(f"channel must be between 0 and {maximum}")
    return channel


def _payload(data, maximum):
    result = bytes(data)
    if len(result) > maximum:
        raise ValueError(f"data must contain at most {maximum} bytes")
    return result


class UTA0504:
    """One open adapter. Use as a context manager or call open() and close()."""

    def __init__(self, device_index=0, dll_dir=None, *, _lib=None):
        if not isinstance(device_index, int) or device_index < 0:
            raise ValueError("device_index must be a non-negative integer")
        self.device_index = device_index
        self.dll_dir = Path(dll_dir) if dll_dir else None
        self._lib = _lib
        self._dll_directory = None
        self.handle = None
        self._receivers = set()

    def _load(self):
        if self._lib is not None:
            return self._lib
        if platform.system() != "Windows":
            raise OSError("UTA0504 requires Windows and the Toomoss USB driver")
        architecture = "x86_64" if ctypes.sizeof(ctypes.c_void_p) == 8 else "x86_32"
        directory = self.dll_dir or Path(__file__).resolve().parent.parent / "sdk" / "libs" / "windows" / architecture
        directory = directory.resolve()
        if not (directory / "USB2XXX.dll").is_file() or not (directory / "libusb-1.0.dll").is_file():
            raise FileNotFoundError(f"Toomoss DLLs not found in {directory}")
        if hasattr(os, "add_dll_directory"):
            self._dll_directory = os.add_dll_directory(str(directory))
        ctypes.WinDLL(str(directory / "libusb-1.0.dll"))
        self._lib = ctypes.WinDLL(str(directory / "USB2XXX.dll"))
        return self._lib

    @staticmethod
    def _check(operation, result):
        if result != 0:
            raise ToomossError(operation, result)
        return result

    def _opened(self):
        if self.handle is None:
            raise RuntimeError("device is not open")
        return self._lib

    def scan(self):
        """Return device handles reported by the SDK, up to 20 adapters."""
        handles = (ctypes.c_uint * 20)()
        count = self._load().USB_ScanDevice(ctypes.byref(handles))
        if count < 0 or count > len(handles):
            raise ToomossError("USB_ScanDevice", count)
        return list(handles[:count])

    def open(self):
        if self.handle is not None:
            return self
        handles = self.scan()
        if self.device_index >= len(handles):
            raise RuntimeError(f"device index {self.device_index} not found; {len(handles)} device(s) detected")
        handle = handles[self.device_index]
        if not self._lib.USB_OpenDevice(handle):
            raise ToomossError("USB_OpenDevice", 0)
        self.handle = handle
        return self

    def close(self):
        if self.handle is None:
            return
        errors = []
        for protocol, channel in tuple(self._receivers):
            result = getattr(self._lib, protocol + "_StopGetMsg")(self.handle, channel)
            if result != 0:
                errors.append(ToomossError(protocol + "_StopGetMsg", result))
        if not self._lib.USB_CloseDevice(self.handle):
            errors.append(ToomossError("USB_CloseDevice", 0))
        else:
            self.handle = None
            self._receivers.clear()
        if errors:
            raise errors[0]

    def __enter__(self):
        return self.open()

    def __exit__(self, exc_type, exc, traceback):
        try:
            self.close()
        except Exception:
            if exc_type is None:
                raise
        return False

    def device_info(self):
        lib = self._opened()
        info = _DeviceInfo()
        functions = ctypes.create_string_buffer(256)
        if not lib.DEV_GetDeviceInfo(self.handle, ctypes.byref(info), functions):
            raise ToomossError("DEV_GetDeviceInfo", 0)
        return {"firmware_name": bytes(info.FirmwareName).decode("ascii", errors="replace"),
                "build_date": bytes(info.BuildDate).decode("ascii", errors="replace"),
                "hardware_version": info.HardwareVersion,
                "firmware_version": info.FirmwareVersion,
                "serial_number": "".join(f"{part:08X}" for part in info.SerialNumber),
                "functions": info.Functions,
                "function_string": functions.value.decode("ascii", errors="replace")}

    def init_can(self, channel=0, bitrate=500000, termination=True):
        lib = self._opened()
        _channel(channel, 1)
        if not isinstance(bitrate, int) or not 0 < bitrate <= 0x7FFFFFFF:
            raise ValueError("bitrate must be a positive 32-bit integer")
        self._check("CAN_Init2", lib.CAN_Init2(self.handle, channel, bitrate, int(termination)))
        config = _CANFilter()
        config.Enable = 1
        self._check("CAN_Filter_Init", lib.CAN_Filter_Init(self.handle, channel, ctypes.byref(config)))

    def init_canfd(self, channel=0, nominal_bitrate=500000, data_bitrate=2000000,
                   termination=True, iso_crc=True):
        lib = self._opened()
        _channel(channel, 1)
        if not all(isinstance(rate, int) and 0 < rate <= 0x7FFFFFFF for rate in (nominal_bitrate, data_bitrate)):
            raise ValueError("bitrates must be positive 32-bit integers")
        self._check("CANFD_Init2", lib.CANFD_Init2(self.handle, channel, nominal_bitrate,
                    data_bitrate, int(termination), int(iso_crc)))

    def start_receive(self, channel=0, *, canfd=False):
        lib = self._opened()
        _channel(channel, 1)
        protocol = "CANFD" if canfd else "CAN"
        key = (protocol, channel)
        if key not in self._receivers:
            self._check(protocol + "_StartGetMsg", getattr(lib, protocol + "_StartGetMsg")(self.handle, channel))
            self._receivers.add(key)

    def stop_receive(self, channel=0, *, canfd=False):
        lib = self._opened()
        _channel(channel, 1)
        protocol = "CANFD" if canfd else "CAN"
        key = (protocol, channel)
        if key in self._receivers:
            self._check(protocol + "_StopGetMsg", getattr(lib, protocol + "_StopGetMsg")(self.handle, channel))
            self._receivers.remove(key)

    def clear_can(self, channel=0, *, canfd=False):
        lib = self._opened()
        _channel(channel, 1)
        operation = "CANFD_ClearMsg" if canfd else "CAN_ClearMsg"
        self._check(operation, getattr(lib, operation)(self.handle, channel))

    def send_can(self, channel, frame, *, canfd=False):
        lib = self._opened()
        _channel(channel, 1)
        if not isinstance(frame, CANFrame):
            raise TypeError("frame must be a CANFrame")
        if not 0 <= frame.arbitration_id <= (0x1FFFFFFF if frame.extended else 0x7FF):
            raise ValueError("arbitration ID is out of range")
        data = _payload(frame.data, 64 if canfd and frame.fd else 8)
        if frame.fd and not canfd:
            raise ValueError("CAN FD frames require canfd=True")
        if frame.bitrate_switch and not frame.fd:
            raise ValueError("bitrate switching requires a CAN FD frame")
        if frame.remote and (frame.fd or data):
            raise ValueError("remote frames cannot contain data or use CAN FD")
        if frame.fd and len(data) not in _FD_LENGTHS:
            raise ValueError("invalid CAN FD data length; pad to a valid DLC length")
        if canfd:
            message = _CANFDMessage()
            message.ID = frame.arbitration_id | (_IDE if frame.extended else 0) | (_RTR if frame.remote else 0)
            message.Flags = (_FDF if frame.fd else 0) | (_BRS if frame.bitrate_switch else 0)
            message.DLC = len(data)
            operation = "CANFD_SendMsg"
        else:
            message = _CANMessage()
            message.ID = frame.arbitration_id
            message.ExternFlag = int(frame.extended)
            message.RemoteFlag = int(frame.remote)
            message.DataLen = len(data)
            operation = "CAN_SendMsg"
        message.Data[:len(data)] = data
        result = getattr(lib, operation)(self.handle, channel, ctypes.byref(message), 1)
        if result != 1:
            raise ToomossError(operation, result)
        return result

    def receive_can(self, channel=0, *, canfd=False, max_frames=100, timeout_ms=0):
        """Return available frames; timeout_ms bounds polling, not individual DLL calls."""
        lib = self._opened()
        _channel(channel, 1)
        if not isinstance(max_frames, int) or not 1 <= max_frames <= 10240:
            raise ValueError("max_frames must be between 1 and 10240")
        if timeout_ms < 0:
            raise ValueError("timeout_ms must not be negative")
        if canfd and ("CANFD", channel) not in self._receivers:
            raise RuntimeError("call start_receive(channel, canfd=True) first")
        message_type = _CANFDMessage if canfd else _CANMessage
        messages = (message_type * max_frames)()
        operation = "CANFD_GetMsg" if canfd else "CAN_GetMsgWithSize"
        deadline = time.monotonic() + timeout_ms / 1000
        while True:
            count = getattr(lib, operation)(self.handle, channel, ctypes.byref(messages), max_frames)
            if count < 0 or count > max_frames:
                raise ToomossError(operation, count)
            if count or time.monotonic() >= deadline:
                break
            time.sleep(min(0.01, max(0, deadline - time.monotonic())))
        frames = []
        for message in messages[:count]:
            if canfd:
                if message.DLC not in _FD_LENGTHS or (not message.Flags & _FDF and message.DLC > 8):
                    raise ValueError(f"invalid received CAN FD data length: {message.DLC}")
                frames.append(CANFrame(message.ID & 0x1FFFFFFF, bytes(message.Data[:message.DLC]),
                              bool(message.ID & _IDE), bool(message.ID & _RTR), bool(message.Flags & _FDF),
                              bool(message.Flags & _BRS), (message.TimeStampHigh << 32) | message.TimeStamp,
                              message.Flags))
            else:
                if message.DataLen > 8:
                    raise ValueError(f"invalid received CAN data length: {message.DataLen}")
                frames.append(CANFrame(message.ID, bytes(message.Data[:message.DataLen]),
                              bool(message.ExternFlag), bool(message.RemoteFlag),
                              timestamp=(message.TimeStampHigh << 32) | message.TimeStamp))
        return frames

    def init_lin(self, channel=0, bitrate=19200, *, master=True):
        lib = self._opened()
        _channel(channel, 3)
        if not isinstance(bitrate, int) or not 0 < bitrate <= 0x7FFFFFFF:
            raise ValueError("bitrate must be a positive 32-bit integer")
        self._check("LIN_EX_Init", lib.LIN_EX_Init(self.handle, channel, bitrate, int(master)))

    def lin_break(self, channel=0):
        lib = self._opened()
        self._check("LIN_EX_MasterBreak", lib.LIN_EX_MasterBreak(self.handle, _channel(channel, 3)))

    def lin_write(self, channel, frame_id, data, *, enhanced_checksum=False):
        lib = self._opened()
        _channel(channel, 3)
        if not 0 <= frame_id <= 0x3F:
            raise ValueError("LIN frame ID must be between 0 and 63")
        data = _payload(data, 8)
        buffer = (ctypes.c_ubyte * 8)(*data)
        logger.info("LIN TX channel=%d ID=0x%02X data=%s; checksum=%s",
                channel, frame_id, data.hex(" ").upper(),
                "enhanced" if enhanced_checksum else "classic")
        self._check("LIN_EX_MasterWrite", lib.LIN_EX_MasterWrite(self.handle, channel, frame_id,
                    buffer, len(data), int(enhanced_checksum)))

    def lin_read(self, channel, frame_id):
        lib = self._opened()
        _channel(channel, 3)
        if not 0 <= frame_id <= 0x3F:
            raise ValueError("LIN frame ID must be between 0 and 63")
        buffer = (ctypes.c_ubyte * 8)()
        count = lib.LIN_EX_MasterRead(self.handle, channel, frame_id, buffer)
        if count <= 0 or count > 8:
            raise ToomossError("LIN_EX_MasterRead", count)
        response = bytes(buffer[:count])
        logger.info("LIN RX channel=%d ID=0x%02X data=%s; bytes=%d",
                    channel, frame_id, response.hex(" ").upper(), count)
        return response

    def lin_uds_request(self, channel, payload, *, nad=0x6F, timeout_ms=1000,
                        request_id=0x3C, response_id=0x3D, separation_ms=5):
        """Send a LIN UDS request and return the reassembled response payload."""
        lib = self._opened()
        _channel(channel, 3)
        data = _payload(payload, 4095)
        if not data:
            raise ValueError("LIN UDS request must not be empty")
        if not all(isinstance(value, int) and 0 <= value <= limit for value, limit in
                   ((nad, 255), (request_id, 63), (response_id, 63), (separation_ms, 255))):
            raise ValueError("invalid LIN UDS address or separation time")
        if not isinstance(timeout_ms, int) or not 1 <= timeout_ms <= 0x7FFFFFFF:
            raise ValueError("timeout_ms must be a positive 32-bit integer")
        address = _LINUDSAddress(request_id, response_id, nad, 0, separation_ms)
        request = (ctypes.c_ubyte * len(data)).from_buffer_copy(data)
        logger.info("UDS TX channel=%d NAD=0x%02X request_id=0x%02X "
                "response_id=0x%02X data=%s; response_timeout_s=%.3f",
                channel, nad, request_id, response_id,
                data.hex(" ").upper(), timeout_ms / 1000)
        self._check("LIN_UDS_Request", lib.LIN_UDS_Request(
            self.handle, channel, ctypes.byref(address), request, len(data)))
        response = (ctypes.c_ubyte * 65536)()
        count = lib.LIN_UDS_Response(self.handle, channel, ctypes.byref(address), response, timeout_ms)
        if count <= 0 or count > 4095:
            raise ToomossError("LIN_UDS_Response", count)
        payload = bytes(response[:count])
        logger.info("UDS RX channel=%d NAD=0x%02X data=%s; bytes=%d",
                    channel, nad, payload.hex(" ").upper(), count)
        return payload

    def lin_upgrade(self, channel, firmware_file, *, send_id=0, receive_id=1,
                    enhanced_checksum=True, frame_interval_ms=10,
                    node=1, firmware_type="APP", log_file=None,
                    poll_timeout_ms=15000, verify_intermediate=True,
                    post_flash_wait_s=0):
        """Flash APP firmware using the captured LIN sequence.

        With verify_intermediate=False, unresolved ECU replies after the initial
        probe are recorded and the sequence continues. SDK failures still raise.
        A completed sequence does not verify that the application can boot.
        """
        self._opened()
        _channel(channel, 3)
        path = Path(firmware_file)
        if not path.is_file():
            raise FileNotFoundError(f"firmware file not found: {path}")
        firmware = path.read_bytes()
        if not firmware:
            raise ValueError("firmware file must not be empty")
        if not all(isinstance(value, int) and 0 <= value <= limit for value, limit in
                   ((send_id, 63), (receive_id, 63))):
            raise ValueError("invalid LIN ID or node address")
        if not isinstance(node, int) or not 0 <= node <= 255:
            raise ValueError("node must be between 0 and 255")
        if not isinstance(frame_interval_ms, int) or not 0 <= frame_interval_ms <= 255:
            raise ValueError("frame_interval_ms must be between 0 and 255")
        if not isinstance(enhanced_checksum, bool) or firmware_type != "APP":
            raise ValueError("enhanced_checksum must be bool and firmware_type must be APP")
        if not 1 <= poll_timeout_ms <= 0x7FFFFFFF:
            raise ValueError("poll_timeout_ms must be a positive 32-bit integer")
        if not isinstance(verify_intermediate, bool):
            raise ValueError("verify_intermediate must be bool")
        if not isinstance(post_flash_wait_s, (int, float)) or not 0 <= post_flash_wait_s <= 86400:
            raise ValueError("post_flash_wait_s must be between 0 and 86400 seconds")

        blocks = [firmware[offset:offset + 256] for offset in range(0, len(firmware), 256)]
        if len(blocks) > 0x10000:
            raise ValueError("firmware exceeds the 16-bit LIN block index")
        log_path = Path(log_file) if log_file else (
            Path(__file__).resolve().parent.parent / "log" /
            f"upgrade_{time.strftime('%Y%m%d_%H%M%S')}_{time.time_ns() % 1_000_000_000:09d}.csv"
        )
        log_path.parent.mkdir(parents=True, exist_ok=True)
        lib = self._opened()
        checksum_type = 1 if enhanced_checksum else 0
        interval_seconds = frame_interval_ms / 1000
        started = time.monotonic()
        last_tx = None
        frame_count = 0
        response_warnings = 0

        def record(writer, stage, direction, lin_id, payload, event=""):
            writer.writerow((f"{time.monotonic() - started:.6f}", stage, direction,
                             f"0x{lin_id:02X}", " ".join(f"{byte:02X}" for byte in payload),
                             "enhanced" if enhanced_checksum else "standard", event))
            log_stream.flush()

        def write_frame(writer, stage, payload):
            nonlocal last_tx, frame_count
            payload = bytes(payload)
            if len(payload) != 8:
                raise ValueError("custom LIN upgrade frames must contain exactly 8 data bytes")
            if last_tx is not None:
                delay = interval_seconds - (time.monotonic() - last_tx)
                if delay > 0:
                    time.sleep(delay)
            buffer = (ctypes.c_ubyte * 8).from_buffer_copy(payload)
            result = lib.LIN_EX_MasterWrite(self.handle, channel, send_id, buffer, 8, checksum_type)
            record(writer, stage, "TX", send_id, payload,
                   "ok" if result == 0 else f"SDK error {result}")
            last_tx = time.monotonic()
            frame_count += 1
            if result != 0:
                raise ToomossError("LIN_EX_MasterWrite", result)

        def read_frame(writer, stage):
            buffer = (ctypes.c_ubyte * 8)()
            count = lib.LIN_EX_MasterRead(self.handle, channel, receive_id, buffer)
            # The SDK also reports failed LIN data reads as -6; USB and
            # adapter errors have separate codes and must not be ignored.
            if count in (0, -6):
                record(writer, stage, "RX", receive_id, b"", "no response")
                return None
            if count <= 0 or count > 8:
                record(writer, stage, "RX", receive_id, b"", f"no response/error {count}")
                raise ToomossError("LIN_EX_MasterRead", count)
            payload = bytes(buffer[:count])
            record(writer, stage, "RX", receive_id, payload)
            return payload

        boot_probe = bytes((node, 0x06, 0xB2, 0x80, 0xFF, 0xFF, 0xFF, 0xFF))
        boot_app = bytes((node, 0x06, 0xF2, 0xAA))
        boot_ready = bytes((node, 0x06, 0xF2, 0x55))
        block_status = bytes((node, 0x06, 0xF4, 0x00))
        block_ready = block_status + b"\x01"
        block_busy = block_status + b"\xff"

        def wait_response(writer, stage, expected, *, request=None, required=False,
                          retryable=(), timeout_ms=None):
            nonlocal response_warnings
            timeout = poll_timeout_ms if timeout_ms is None else min(poll_timeout_ms, timeout_ms)
            if not verify_intermediate and not required:
                timeout = min(timeout, 2500)
            deadline = time.monotonic() + timeout / 1000
            last_response = None
            while True:
                if request is not None:
                    write_frame(writer, stage, request)
                time.sleep(0.03)
                response = read_frame(writer, stage)
                if response is not None:
                    if response.startswith(expected):
                        return response
                    last_response = response
                    if verify_intermediate and not required and not response.startswith(retryable):
                        raise RuntimeError(f"{stage}: unexpected LIN response {response.hex(' ')}")
                if time.monotonic() >= deadline:
                    break
                if request is not None:
                    time.sleep(0.05)
            detail = last_response.hex(" ") if last_response is not None else "no response"
            message = f"{stage}: timed out waiting for expected LIN reply; last reply: {detail}"
            if required or verify_intermediate:
                raise TimeoutError(message)
            response_warnings += 1
            record(writer, stage, "WARN", receive_id, b"", message)

        with log_path.open("w", encoding="utf-8", newline="") as log_stream:
            writer = csv.writer(log_stream)
            writer.writerow(("elapsed_s", "stage", "direction", "lin_id", "data_hex", "checksum", "result"))
            log_stream.flush()
            try:
                record(writer, "start", "INFO", send_id, b"", f"firmware={path}; bytes={len(firmware)}")

                boot = wait_response(
                    writer, "boot_probe", (boot_app, boot_ready, block_ready, block_busy),
                    request=boot_probe, required=True,
                )
                if boot.startswith(boot_app):
                    write_frame(writer, "enter_boot", (node, 0x06, 0xB3, 0xC1, 0x42, 0x4F, 0x4F, 0x54))
                    time.sleep(0.325)
                    wait_response(writer, "boot_confirm", boot_ready, request=boot_probe, retryable=(boot_app,))

                write_frame(writer, "prepare_init", (node, 0x06, 0xB4, 0x42, 0x00, 0x01, 0x11, 0x50))
                wait_response(writer, "prepare_init", (block_busy, block_ready), timeout_ms=750,
                              retryable=(boot_ready,))
                delay = 0.75 - (time.monotonic() - last_tx)
                if delay > 0:
                    time.sleep(delay)

                for block_index, raw_block in enumerate(blocks):
                    stage = f"block_{block_index:04X}"
                    poll = bytes((node, 0x06, 0xB4, 0x03, 0x00, block_index >> 8, block_index & 0xFF, 0x00))
                    wait_response(writer, f"poll_{block_index:04X}", block_ready,
                                  request=poll, retryable=(block_busy, boot_ready))
                    pdu = bytes((0xB4, 0xC4)) + raw_block
                    length = len(pdu)
                    first = bytes((node, 0x10 | ((length >> 8) & 0x0F), length & 0xFF)) + pdu[:5]
                    write_frame(writer, f"{stage}_ff", first.ljust(8, b"\xFF"))
                    for sequence, offset in enumerate(range(5, len(pdu), 6), start=1):
                        chunk = pdu[offset:offset + 6].ljust(6, b"\xFF")
                        write_frame(writer, f"{stage}_cf", bytes((node, 0x20 | (sequence & 0x0F))) + chunk)

                    crc = binascii.crc_hqx(raw_block, 0)
                    write_frame(writer, f"{stage}_crc", (
                        node, 0x06, 0xB4, 0x85, (crc >> 8) & 0xFF, crc & 0xFF, 0xFF, 0xFF
                    ))
                    wait_response(writer, f"{stage}_crc_ack", (block_busy, block_ready), timeout_ms=500)
                    minimum_gap = 0.5 if block_index == len(blocks) - 1 else 0.25
                    delay = minimum_gap - (time.monotonic() - last_tx)
                    if delay > 0:
                        time.sleep(delay)

                write_frame(writer, "select_app", (node, 0x06, 0xB4, 0x06, 0x41, 0x50, 0x50, 0xFF))
                time.sleep(0.32)
                write_frame(writer, "final_probe", boot_probe)
                wait_response(writer, "final_probe", boot_ready, timeout_ms=500)
                if post_flash_wait_s > 0:
                    record(writer, "post_wait", "INFO", send_id, b"", f"sleep {post_flash_wait_s:.1f}s")
                    time.sleep(post_flash_wait_s)
                record(writer, "complete", "INFO", send_id, b"",
                       f"blocks={len(blocks)}; bytes={len(firmware)}; response_warnings={response_warnings}")
                log_stream.flush()
            except Exception as error:
                record(writer, "failed", "ERROR", send_id, b"", repr(error))
                log_stream.flush()
                raise

        return {"firmware_file": str(path), "bytes": len(firmware), "blocks": len(blocks),
                "frames_sent": frame_count, "log_file": str(log_path), "response_warnings": response_warnings,
                "checksum": "CRC-16/CCITT poly=0x1021 init=0x0000 xorout=0"}

    def lin_set_slave_response(self, channel, frame_id, data, *, enhanced_checksum=False):
        lib = self._opened()
        _channel(channel, 3)
        if not 0 <= frame_id <= 0x3F:
            raise ValueError("LIN frame ID must be between 0 and 63")
        data = _payload(data, 8)
        message = _LINMessage()
        message.PID = frame_id
        message.MsgType = 3
        message.CheckType = int(enhanced_checksum)
        message.DataLen = len(data)
        message.Data[:len(data)] = data
        self._check("LIN_EX_SlaveSetIDMode", lib.LIN_EX_SlaveSetIDMode(
                    self.handle, channel, ctypes.byref(message), 1))

    def receive_lin(self, channel=0, max_frames=100):
        lib = self._opened()
        _channel(channel, 3)
        if not isinstance(max_frames, int) or not 1 <= max_frames <= 10240:
            raise ValueError("max_frames must be between 1 and 10240")
        messages = (_LINMessage * max_frames)()
        count = lib.LIN_EX_GetMsg(self.handle, channel, ctypes.byref(messages), max_frames)
        if count < 0 or count > max_frames:
            raise ToomossError("LIN_EX_GetMsg", count)
        result = []
        for message in messages[:count]:
            if message.DataLen > 8:
                raise ValueError(f"invalid received LIN data length: {message.DataLen}")
            result.append({"pid": message.PID, "data": bytes(message.Data[:message.DataLen]),
                           "message_type": message.MsgType, "checksum_type": message.CheckType,
                           "checksum": message.Check, "timestamp": message.Timestamp})
        return result

    def init_pwm(self, channel, prescaler, precision, pulse, *, phase=0, polarity=1):
        """UTA0504: channels 0-3 are LIN1-4, channels 4-5 are DO0-1; clock 240 MHz."""
        lib = self._opened()
        _channel(channel, 5)
        if not 1 <= prescaler <= 65535 or not 1 <= precision <= 65535:
            raise ValueError("prescaler and precision must be between 1 and 65535")
        if not 0 <= pulse <= precision or not 0 <= phase < precision or polarity not in (0, 1):
            raise ValueError("invalid PWM pulse, phase or polarity")
        config = _PWMConfig()
        config.ChannelMask = 1 << channel
        config.Prescaler[channel], config.Precision[channel] = prescaler, precision
        config.Pulse[channel], config.Phase[channel], config.Polarity[channel] = pulse, phase, polarity
        self._check("PWM_Init", lib.PWM_Init(self.handle, ctypes.byref(config)))

    def start_pwm(self, channel, runtime_us):
        lib = self._opened()
        _channel(channel, 5)
        if not isinstance(runtime_us, int) or not 0 <= runtime_us <= 0xFFFFFFFF:
            raise ValueError("runtime_us must be an unsigned 32-bit integer")
        self._check("PWM_Start", lib.PWM_Start(self.handle, 1 << channel, runtime_us))

    def stop_pwm(self, channel):
        lib = self._opened()
        self._check("PWM_Stop", lib.PWM_Stop(self.handle, 1 << _channel(channel, 5)))

    def start_pwm_capture(self, channel, time_precision_us):
        lib = self._opened()
        _channel(channel, 1)
        if not isinstance(time_precision_us, int) or not 1 <= time_precision_us <= 255:
            raise ValueError("time_precision_us must be between 1 and 255")
        self._check("PWM_CAP_Init", lib.PWM_CAP_Init(self.handle, channel, time_precision_us))

    def read_pwm_capture(self, channel):
        lib = self._opened()
        _channel(channel, 1)
        capture = _PWMCapture()
        self._check("PWM_CAP_GetData", lib.PWM_CAP_GetData(self.handle, channel, ctypes.byref(capture)))
        return {"low_ticks": capture.LowValue, "high_ticks": capture.HighValue}

    def stop_pwm_capture(self, channel):
        lib = self._opened()
        self._check("PWM_CAP_Stop", lib.PWM_CAP_Stop(self.handle, _channel(channel, 1)))