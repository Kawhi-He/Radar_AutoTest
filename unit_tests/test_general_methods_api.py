import ctypes
import binascii
import csv
import runpy
import tempfile
import unittest
from itertools import count
from pathlib import Path
from types import SimpleNamespace

import pytest

from GenaraApi import GeneralMethods as gm


def load_fct_case(number):
    root = Path(__file__).resolve().parents[1]
    suffix = "_NRC暂不支持测试" if number in {"004", "006", "011", "019"} else ""
    path = root / "tests" / f"FCT_Mode-01-{number}{suffix}.py"
    return runpy.run_path(str(path))[f"FCT_Mode_01_{number}"]


class FakeLibrary:
    def __init__(self):
        self.calls = []
        self.send_result = 1
        self.receive_result = 0
        self.lin_tx = []
        self.lin_rx = []
        self.b2_count = 0

    def USB_ScanDevice(self, pointer):
        ctypes.cast(pointer, ctypes.POINTER(ctypes.c_uint))[0] = 123
        return 1

    def USB_OpenDevice(self, handle):
        self.calls.append(("open", handle))
        return 1

    def USB_CloseDevice(self, handle):
        self.calls.append(("close", handle))
        return 1

    def CAN_Init2(self, *args):
        self.calls.append(("init_can",) + args)
        return 0

    def CAN_Filter_Init(self, handle, channel, pointer):
        config = ctypes.cast(pointer, ctypes.POINTER(gm._CANFilter)).contents
        self.calls.append(("filter", channel, config.Enable, config.MASK_Std_Ext))
        return 0

    def CANFD_Init2(self, *args):
        self.calls.append(("init_canfd",) + args)
        return 0

    def CANFD_StartGetMsg(self, handle, channel):
        self.calls.append(("start", handle, channel))
        return 0

    def CANFD_StopGetMsg(self, handle, channel):
        self.calls.append(("stop", handle, channel))
        return 0

    def CANFD_SendMsg(self, handle, channel, pointer, count):
        message = ctypes.cast(pointer, ctypes.POINTER(gm._CANFDMessage)).contents
        self.calls.append(("send_fd", message.ID, message.Flags, bytes(message.Data[:message.DLC])))
        return self.send_result

    def CAN_SendMsg(self, handle, channel, pointer, count):
        message = ctypes.cast(pointer, ctypes.POINTER(gm._CANMessage)).contents
        self.calls.append(("send_can", message.ID, message.ExternFlag, bytes(message.Data[:message.DataLen])))
        return self.send_result

    def CANFD_GetMsg(self, handle, channel, pointer, size):
        self.calls.append(("receive_fd", size))
        if self.receive_result == 1:
            message = ctypes.cast(pointer, ctypes.POINTER(gm._CANFDMessage)).contents
            message.ID, message.DLC, message.Flags = 0x80000123, 12, 5
            message.TimeStampHigh, message.TimeStamp = 1, 2
            message.Data[:12] = bytes(range(12))
        return self.receive_result

    def LIN_EX_MasterWrite(self, handle, channel, frame_id, data, length, checksum):
        payload = bytes(data[:length])
        self.calls.append(("lin_write", channel, frame_id, payload, checksum))
        self.lin_tx.append(payload)
        if len(payload) < 4:
            return 0
        if payload[2] == 0xB2:
            self.b2_count += 1
            if self.b2_count == 1:
                self.lin_rx.append(bytes((1, 6, 0xF2, 0xAA, 1, 0x11, 0x0A, 0)))
            else:
                self.lin_rx.append(bytes((1, 6, 0xF2, 0x55, 1, 2, 0, 0)))
        elif payload[2] == 0xB4 and payload[3] == 0x03:
            self.lin_rx.append(bytes((1, 6, 0xF4, 0, 1, 0, 0xFF, 0xFF)))
        elif payload[2] == 0xB4 and payload[3] == 0x85:
            self.lin_rx.append(bytes((1, 6, 0xF4, 0, 0xFF, 0xFF, 0xFF, 0xFF)))
        elif payload[2] == 0xB4 and payload[3] == 0x42:
            self.lin_rx.append(bytes((1, 6, 0xF4, 0, 0xFF, 0xFF, 0xFF, 0xFF)))
        return 0

    def LIN_EX_MasterRead(self, handle, channel, frame_id, data):
        if not self.lin_rx:
            return 0
        payload = self.lin_rx.pop(0)
        data[:len(payload)] = payload
        self.calls.append(("lin_read", channel, frame_id, payload))
        return len(payload)

    def LIN_EX_SlaveSetIDMode(self, handle, channel, pointer, count):
        message = ctypes.cast(pointer, ctypes.POINTER(gm._LINMessage)).contents
        self.calls.append(("lin_slave", channel, message.PID, message.MsgType,
                           message.CheckType, bytes(message.Data[:message.DataLen])))
        return 0

    def LIN_EX_GetMsg(self, handle, channel, pointer, size):
        message = ctypes.cast(pointer, ctypes.POINTER(gm._LINMessage)).contents
        message.PID, message.DataLen, message.Data[0] = 0x81, 1, 0xFF
        return 1

    def PWM_Init(self, handle, pointer):
        config = ctypes.cast(pointer, ctypes.POINTER(gm._PWMConfig)).contents
        self.calls.append(("pwm", config.ChannelMask, config.Prescaler[4],
                           config.Precision[4], config.Pulse[4]))
        return 0

    def LIN_UDS_Request(self, handle, channel, pointer, data, length):
        address = ctypes.cast(pointer, ctypes.POINTER(gm._LINUDSAddress)).contents
        self.calls.append(("uds_request", channel, address.ReqID, address.ResID,
                           address.NAD, address.CheckType, address.STmin, bytes(data[:length])))
        return 0

    def LIN_UDS_Response(self, handle, channel, pointer, data, timeout):
        response = b"\x62\xf1\x00" + bytes(range(23))
        data[:len(response)] = response
        return len(response)

    def CAN_ClearMsg(self, handle, channel):
        self.calls.append(("clear_can", channel))
        return 0


@pytest.mark.parametrize("truncate", [False, True])
def test_lin_uds_public_method_reassembles_f195(truncate, monkeypatch, capsys, caplog):
    version = b"AM100AA_F_1.20_1.017.010_FR_BETA20261126_V01"
    payload = b"\x62\xF1\x95" + (version + b"\0\x01Hx").ljust(64, b"\0")
    frames = [b"\x6F\x10\x43" + payload[:5]]
    for sequence, offset in enumerate(range(5, len(payload), 6), 1):
        frame = bytes([0x6F, 0x20 | sequence]) + payload[offset:offset + 6]
        frames.append(frame.ljust(8, b"\xFF"))
    tick = count()
    monkeypatch.setattr(gm, "time", SimpleNamespace(
        monotonic=lambda: next(tick) * 0.05, sleep=lambda _: None,
    ))
    lib = FakeLibrary()
    lib.lin_rx = frames[:9] if truncate else frames.copy()
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0, drain_lin=lib.lin_rx.clear)
        passed = gm.lin_uds_send_and_check(
            bus, step_desc="F195",
            cmd_hex="03 22 F1 95", expected_response="6F 10 43 62 F1 95",
        )
    assert lib.lin_tx[0] == bytes.fromhex("7F 03 22 F1 95 FF FF FF")
    output = capsys.readouterr().out
    if truncate:
        assert not passed
        assert "Verify: [FAIL] FAIL" in output
        assert "53/67 UDS bytes" in caplog.text
    else:
        assert passed
        assert "Length: 96 bytes" in output
        assert f"[Payload] {version.decode('ascii')}\n" in output
        assert f"RSID=62 DATA={payload[1:].hex(' ').upper()}\n" in output


@pytest.mark.parametrize("sn", [b"AG791026262607310035503", bytes(range(23))])
def test_lin_uds_public_method_prints_complete_sn_without_frame_padding(sn, capsys):
    payload = b"\x62\xF1\x00" + sn
    lib = FakeLibrary()
    lib.lin_rx = [b"\x6F\x10\x1A" + payload[:5]]
    for sequence, offset in enumerate(range(5, len(payload), 6), 1):
        frame = bytes([0x6F, 0x20 | sequence]) + payload[offset:offset + 6]
        lib.lin_rx.append(frame.ljust(8, b"\xFF"))
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        assert gm.lin_uds_send_and_check(
            bus, step_desc="F100",
            cmd_hex="6F 03 22 F1 00 FF FF FF",
            expected_response="6F 10 1A 62 F1 00", raw_frame=True,
        )
    output = capsys.readouterr().out
    assert f"UDS Response: RSID=62 DATA=F1 00 {sn.hex(' ').upper()}\n" in output
    assert f"[SN HEX] {sn.hex(' ').upper()}\n" in output
    expected_text = sn.decode("ascii") if sn.startswith(b"AG") else repr(sn)
    assert f"[SN] {expected_text}\n" in output


def test_lin_uds_repeated_calls_log_steps_without_repeating_case_headers(capsys):
    lib = FakeLibrary()
    lib.lin_rx = [
        bytes.fromhex("6F 02 50 62 FF FF FF FF"),
        bytes.fromhex("6F 06 62 F1 93 48 30 34"),
    ]
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        assert gm.lin_uds_send_and_check(
            bus, step_desc="Enter FCT",
            cmd_hex="6F 06 10 62 52 24 64 59", expected_response="6F 02 50 62",
            raw_frame=True,
        )
        assert gm.lin_uds_send_and_check(
            bus, step_desc="Read hardware version",
            cmd_hex="6F 03 22 F1 93 FF FF FF", expected_response="6F 06 62 F1 93",
            raw_frame=True,
        )
    output = capsys.readouterr().out
    assert output.count("Step: Enter FCT") == 1
    assert output.count("Step: Read hardware version") == 1
    assert "FCT_Mode-01-005" not in output
    assert "=" * 70 not in output
    assert output.count("LIN Send:") == 2
    assert output.count("Verify: [OK] PASS") == 2


def test_lin_uds_public_method_accepts_expected_negative_response(capsys):
    lib = FakeLibrary()
    lib.lin_rx = [bytes.fromhex("6F 03 7F 22 31 FF FF FF")]
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        assert gm.lin_uds_send_and_check(
            bus, step_desc="F196",
            cmd_hex="03 22 F1 96", expected_response="6F 03 7F 22 31",
        )
    assert "Verify: [OK] PASS" in capsys.readouterr().out


def test_lin_uds_public_method_sends_raw_fct_entry_frame(capsys):
    lib = FakeLibrary()
    lib.lin_rx = [bytes.fromhex("6F 02 50 62 FF FF FF FF")]
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        assert gm.lin_uds_send_and_check(
            bus,
            step_desc="进入FCT模式",
            cmd_hex="6F 06 10 62 52 24 64 59",
            expected_response="6F 02 50 62",
            raw_frame=True,
        )
    assert lib.lin_tx == [bytes.fromhex("6F 06 10 62 52 24 64 59")]
    assert "LIN Send: 3C 6F 06 10 62 52 24 64 59" in capsys.readouterr().out


@pytest.mark.parametrize("enter_fct", [True, False])
def test_f196_requires_successful_fct_entry(enter_fct, capsys):
    case = load_fct_case("004")
    lib = FakeLibrary()
    lib.lin_rx = [
        bytes.fromhex("6F 02 50 62 FF FF FF FF" if enter_fct else "6F 03 7F 10 31 FF FF FF"),
        bytes.fromhex("6F 03 7F 22 31 FF FF FF"),
    ]
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        if enter_fct:
            case(bus, {})
        else:
            with pytest.raises(pytest.fail.Exception, match="FCT mode entry"):
                case(bus, {})
    expected_frames = [bytes.fromhex("6F 06 10 62 52 24 64 59")]
    if enter_fct:
        expected_frames.append(bytes.fromhex("7F 03 22 F1 96 FF FF FF"))
    assert lib.lin_tx == expected_frames
    output = capsys.readouterr().out
    assert ("Verify: [FAIL] FAIL" in output) == (not enter_fct)


@pytest.mark.parametrize("number,enter_fct,command,response", [
    ("001", False, "06 10 62 52 24 64 59", "02 50 62 FF FF FF FF"),
    ("002", False, "06 10 62 52 24 64 57", "03 7F 10 31 FF FF FF"),
    ("005", True, "03 22 F1 93 FF FF FF", "06 62 F1 93 48 30 34"),
    ("006", True, "03 22 F1 94 FF FF FF", "03 7F 22 31 FF FF FF"),
    ("011", True, "02 22 F0 04 FF FF FF", "03 7F 22 31 FF FF FF"),
    ("013", True, "02 2E 60 01 FF FF FF", "03 7F 2E 31 FF FF FF"),
    ("015", True, "02 22 60 00 FF FF FF", "03 7F 22 31 FF FF FF"),
    ("018", True, "02 10 01 FF FF FF FF", "02 50 01 FF FF FF FF"),
    ("019", True, "03 10 01 FF FF FF FF", "03 7F 10 31 FF FF FF"),
])
def test_added_fct_cases_send_exact_frames(number, enter_fct, command, response, capsys):
    case = load_fct_case(number)
    lib = FakeLibrary()
    expected_frames = []
    if enter_fct:
        lib.lin_rx.append(bytes.fromhex("6F 02 50 62 FF FF FF FF"))
        expected_frames.append(bytes.fromhex("6F 06 10 62 52 24 64 59"))
    lib.lin_rx.append(bytes.fromhex("6F " + response))
    if number == "018":
        lib.lin_rx.append(bytes.fromhex("6F 02 50 62 FF FF FF FF"))
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        case(bus, {})
    expected_frames.append(bytes.fromhex("6F " + command))
    if number == "018":
        expected_frames.append(bytes.fromhex("6F 06 10 62 52 24 64 59"))
    assert lib.lin_tx == expected_frames
    assert all(call[2] == 0x3C for call in lib.calls if call[0] == "lin_write")
    assert "Verify: [FAIL]" not in capsys.readouterr().out


@pytest.mark.parametrize("exit_ok,restore_ok", [(False, True), (True, False)])
def test_customer_mode_case_restores_fct_and_reports_failures(exit_ok, restore_ok, capsys):
    case = load_fct_case("018")
    lib = FakeLibrary()
    lib.lin_rx = [
        bytes.fromhex("6F 02 50 62 FF FF FF FF"),
        bytes.fromhex("6F 02 50 01 FF FF FF FF" if exit_ok else "6F 03 7F 10 31 FF FF FF"),
        bytes.fromhex("6F 02 50 62 FF FF FF FF" if restore_ok else "6F 03 7F 10 31 FF FF FF"),
    ]
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        expected_error = "FCT mode restoration" if exit_ok else "Customer mode entry"
        with pytest.raises(pytest.fail.Exception, match=expected_error):
            case(bus, {})
    assert lib.lin_tx == [
        bytes.fromhex("6F 06 10 62 52 24 64 59"),
        bytes.fromhex("6F 02 10 01 FF FF FF FF"),
        bytes.fromhex("6F 06 10 62 52 24 64 59"),
    ]
    assert "恢复到FCT模式（恢复环境）" in capsys.readouterr().out


@pytest.mark.parametrize("frame,valid", [
    ("6F 06 62 F1 93 48 30 34", True),
    ("6F 06 62 F1 93", False),
    ("6F 06 62 F1 93 48 30", False),
])
def test_hardware_version_requires_three_actual_data_bytes(frame, valid, capsys):
    case = load_fct_case("005")
    lib = FakeLibrary()
    lib.lin_rx = [
        bytes.fromhex("6F 02 50 62 FF FF FF FF"),
        bytes.fromhex(frame),
    ]
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        if valid:
            case(bus, {})
        else:
            with pytest.raises(pytest.fail.Exception, match="exactly 3 data bytes"):
                case(bus, {})
    output = capsys.readouterr().out
    if valid:
        assert "[Hardware Version] H04" in output
        assert "[Hardware Version HEX] 48 30 34" in output
        assert "Hardware Version Verify: [OK] PASS" in output
    else:
        assert "Hardware Version Verify: [FAIL] FAIL" in output
        assert "Hardware Version Verify: [OK] PASS" not in output


@pytest.mark.parametrize("number", ["001_1", "009"])
@pytest.mark.parametrize("sn", [b"AG791026262607310035503", bytes(range(23))])
@pytest.mark.parametrize("write_response", [b"\x7F\x2E\x13", b"\x6E\xF1\x00", b"\x7F\x22\x13"])
def test_sn_cases_write_only_the_current_device_sn(number, sn, write_response, capsys):
    name = f"FCT_Mode_01_{number}"
    case = load_fct_case(number)
    config = {name.lower(): {"sn_data_hex": "00 " * 23}}
    lib = FakeLibrary()
    lib.lin_rx = [bytes.fromhex("6F 02 50 01 FF FF FF FF")]
    payload = b"\x62\xF1\x00" + sn
    lib.lin_rx.append(b"\x6F\x10\x1A" + payload[:5])
    for sequence, offset in enumerate(range(5, len(payload), 6), 1):
        frame = bytes([0x6F, 0x20 | sequence]) + payload[offset:offset + 6]
        lib.lin_rx.append(frame.ljust(8, b"\xFF"))

    def reject_sn(handle, channel, address, response, timeout):
        response[:len(write_response)] = write_response
        return len(write_response)

    lib.LIN_UDS_Response = reject_sn
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        if write_response == b"\x7F\x2E\x13":
            case(bus, config)
        else:
            with pytest.raises(pytest.fail.Exception, match="7F 2E 13"):
                case(bus, config)
    assert lib.lin_tx == [
        bytes.fromhex("6F 02 10 01 FF FF FF FF"),
        bytes.fromhex("6F 03 22 F1 00 FF FF FF"),
    ]
    assert [call[-1] for call in lib.calls if call[0] == "uds_request"] == [
        b"\x2E\xF1\x00" + sn,
    ]
    output = capsys.readouterr().out
    assert "LIN Send: 3C 6F 02 10 01" in output
    assert output.index("LIN Receive: 6F 02 50 01") < output.index("UDS Send: 2E F1 00")
    assert f"UDS Receive: {write_response.hex(' ').upper()}" in output
    write_output = output[output.index("UDS Send: 2E F1 00"):]
    assert "Expected: 7F 2E 13 (LIN: 3D 6F 03 7F 2E 13)" in write_output
    if write_response == b"\x7F\x2E\x13":
        assert "Verify: [OK] PASS" in write_output
        assert "否定响应校验通过" in write_output
    else:
        assert "Verify: [FAIL] FAIL" in write_output
        assert "否定响应校验通过" not in write_output


@pytest.mark.parametrize("sn_response", [
    None, b"\x62\xF1\x00" + bytes(22), b"\x62\xF1\x00" + bytes(24),
    b"\x62\xF1\x01" + bytes(23),
])
@pytest.mark.parametrize("number", ["001_1", "009"])
def test_sn_read_failure_or_invalid_payload_blocks_writing(number, sn_response, monkeypatch):
    case = load_fct_case(number)
    commands = []

    def check_step(bus, **kwargs):
        commands.append(kwargs["cmd_hex"])
        return True

    monkeypatch.setitem(case.__globals__, "lin_uds_send_and_check", check_step)

    def read_sn(bus, **kwargs):
        commands.append(kwargs["cmd_hex"])
        return sn_response

    monkeypatch.setitem(case.__globals__, "lin_uds_send_and_receive", read_sn)
    with pytest.raises(pytest.fail.Exception, match="SN"):
        case(SimpleNamespace(), {})
    assert commands == ["6F 02 10 01 FF FF FF FF", "6F 03 22 F1 00 FF FF FF"]


@pytest.mark.parametrize("failure", [
    None, "write-rejected", "write-response-lost", "test-readback", "restore-readback",
])
def test_fct_sn_write_restores_original_even_after_failed_write(failure, monkeypatch, capsys):
    case = load_fct_case("008")
    original_sn = b"AG791026262607310035503"
    test_sn = bytes(range(23))
    monkeypatch.setitem(case.__globals__, "token_bytes", lambda length: test_sn)

    class SNDevice:
        def __init__(self):
            self.sn = original_sn
            self.frames = []
            self.writes = []

        def lin_write(self, channel, frame_id, data):
            assert (channel, frame_id) == (0, 0x3C)
            if data == bytes.fromhex("6F 06 10 62 52 24 64 59"):
                self.frames.append(bytes.fromhex("6F 02 50 62 FF FF FF FF"))
                return
            assert data == bytes.fromhex("6F 03 22 F1 00 FF FF FF")
            sn = original_sn if failure == "test-readback" and len(self.writes) == 1 else self.sn
            payload = b"\x62\xF1\x00" + sn
            self.frames.append(b"\x6F\x10\x1A" + payload[:5])
            for sequence, offset in enumerate(range(5, len(payload), 6), 1):
                frame = bytes([0x6F, 0x20 | sequence]) + payload[offset:offset + 6]
                self.frames.append(frame.ljust(8, b"\xFF"))

        def lin_read(self, channel, frame_id):
            assert (channel, frame_id) == (0, 0x3D)
            return self.frames.pop(0)

        def lin_uds_request(self, channel, payload, *, nad, timeout_ms):
            assert (channel, nad, timeout_ms) == (0, 0x6F, 1000)
            assert len(payload) == 26 and payload.startswith(b"\x2E\xF1\x00")
            self.writes.append(payload)
            if failure != "restore-readback" or len(self.writes) == 1:
                self.sn = payload[3:]
            if len(self.writes) == 1:
                if failure == "write-response-lost":
                    raise gm.ToomossError("LIN_UDS_Response", 0)
                if failure == "write-rejected":
                    return b"\x7F\x2E\x31"
            return b"\x6E\xF1\x00"

    device = SNDevice()
    bus = SimpleNamespace(device=device, lin_channel=0)
    if failure == "write-response-lost":
        with pytest.raises(gm.ToomossError, match="LIN_UDS_Response"):
            case(bus, {})
    elif failure:
        with pytest.raises(pytest.fail.Exception):
            case(bus, {})
    else:
        case(bus, {})
    assert device.writes == [b"\x2E\xF1\x00" + test_sn, b"\x2E\xF1\x00" + original_sn]
    output = capsys.readouterr().out
    if failure == "restore-readback":
        assert "Restore SN Verify: [FAIL] FAIL" in output
    else:
        assert device.sn == original_sn
        assert "Restore SN Verify: [OK] PASS" in output


@pytest.mark.parametrize("original_response", [None, b"\x62\xF1\x00" + bytes(22)])
def test_fct_sn_write_never_writes_without_valid_original(original_response, monkeypatch, capsys):
    case = load_fct_case("008")
    monkeypatch.setitem(case.__globals__, "lin_uds_send_and_check", lambda *args, **kwargs: True)
    monkeypatch.setitem(
        case.__globals__, "lin_uds_send_and_receive", lambda *args, **kwargs: original_response,
    )
    with pytest.raises(pytest.fail.Exception, match="Original SN"):
        case(SimpleNamespace(), {})
    assert "未尝试写入SN" in capsys.readouterr().out


@pytest.mark.parametrize("number", ["001_1", "005", "006", "008", "009", "011", "013", "015", "018", "019"])
def test_case_setup_rejects_negative_response(number, capsys):
    case = load_fct_case(number)
    lib = FakeLibrary()
    lib.lin_rx = [bytes.fromhex("6F 03 7F 10 31 FF FF FF")]
    if number == "018":
        lib.lin_rx.append(bytes.fromhex("6F 02 50 62 FF FF FF FF"))
    with gm.UTA0504(_lib=lib) as device:
        bus = SimpleNamespace(device=device, lin_channel=0)
        with pytest.raises(pytest.fail.Exception, match="mode entry"):
            case(bus, {})
    assert len(lib.lin_tx) == (2 if number == "018" else 1)
    assert not any(call[0] == "uds_request" for call in lib.calls)
    assert "Verify: [FAIL] FAIL" in capsys.readouterr().out


class GeneralMethodsTests(unittest.TestCase):
    def setUp(self):
        self.lib = FakeLibrary()
        self.device = gm.UTA0504(_lib=self.lib).open()

    def tearDown(self):
        self.device.close()

    def test_device_and_classic_can(self):
        self.device.init_can(0, 500000, False)
        self.device.send_can(0, gm.CANFrame(0x123, b"\x01\xff"))
        self.assertIn(("filter", 0, 1, 0), self.lib.calls)
        self.assertIn(("send_can", 0x123, 0, b"\x01\xff"), self.lib.calls)

    def test_canfd_send_receive_and_close(self):
        self.device.init_canfd(1)
        self.device.start_receive(1, canfd=True)
        self.device.send_can(1, gm.CANFrame(0x123, bytes(range(12)), extended=True,
                                          fd=True, bitrate_switch=True), canfd=True)
        self.assertIn(("send_fd", 0x80000123, 5, bytes(range(12))), self.lib.calls)
        self.lib.receive_result = 1
        frame = self.device.receive_can(1, canfd=True, max_frames=2)[0]
        self.assertEqual((frame.arbitration_id, frame.data, frame.timestamp),
                         (0x123, bytes(range(12)), (1 << 32) + 2))
        self.assertTrue(frame.extended and frame.fd and frame.bitrate_switch)
        self.device.close()
        self.assertEqual(self.lib.calls[-2:], [("stop", 123, 1), ("close", 123)])

    def test_reject_invalid_frames_and_partial_send(self):
        for frame in (gm.CANFrame(0x800), gm.CANFrame(1, b"x" * 9, fd=True),
                      gm.CANFrame(1, b"x", remote=True), gm.CANFrame(1, bitrate_switch=True)):
            with self.assertRaises(ValueError):
                self.device.send_can(0, frame, canfd=True)
        self.lib.send_result = 0
        with self.assertRaises(gm.ToomossError) as error:
            self.device.send_can(0, gm.CANFrame(1))
        self.assertEqual(error.exception.code, 0)

    def test_lin_and_pwm(self):
        self.device.lin_write(0, 0x3C, b"\x80\xff", enhanced_checksum=True)
        self.device.lin_set_slave_response(3, 0x22, b"\xaa", enhanced_checksum=True)
        self.assertEqual(self.device.receive_lin(3, 1)[0]["data"], b"\xff")
        self.device.init_pwm(4, 10, 100, 30)
        self.assertIn(("lin_write", 0, 0x3C, b"\x80\xff", 1), self.lib.calls)
        self.assertIn(("lin_slave", 3, 0x22, 3, 1, b"\xaa"), self.lib.calls)
        self.assertIn(("pwm", 16, 10, 100, 30), self.lib.calls)

    def test_lin_uds_and_can_clear(self):
        response = self.device.lin_uds_request(0, b"\x22\xf1\x00")
        self.assertEqual(response, b"\x62\xf1\x00" + bytes(range(23)))
        self.assertIn(("uds_request", 0, 0x3C, 0x3D, 0x6F, 0, 5,
                       b"\x22\xf1\x00"), self.lib.calls)
        self.device.clear_can(0)
        self.assertIn(("clear_can", 0), self.lib.calls)

    def test_lin_upgrade_replays_custom_protocol_and_logs_frames(self):
        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            image = bytes(range(256))
            firmware.write_bytes(image)
            log_file = Path(directory) / "capture.csv"
            result = self.device.lin_upgrade(
                0, firmware, send_id=0, receive_id=1, enhanced_checksum=True,
                frame_interval_ms=0, node=1, firmware_type="APP", log_file=log_file)

            self.assertEqual((result["bytes"], result["blocks"]), (256, 1))
            self.assertEqual(result["checksum"], "CRC-16/CCITT poly=0x1021 init=0x0000 xorout=0")
            self.assertEqual(self.lib.lin_tx[3], bytes.fromhex("01 06 B4 42 00 01 11 50"))
            self.assertEqual(self.lib.lin_tx[4], bytes.fromhex("01 06 B4 03 00 00 00 00"))
            self.assertEqual(self.lib.lin_tx[5], bytes.fromhex("01 11 02 B4 C4 00 01 02"))
            self.assertEqual(self.lib.lin_tx[-2], bytes((1, 6, 0xB4, 0x06, 0x41, 0x50, 0x50, 0xFF)))
            crc = binascii.crc_hqx(image, 0)
            crc_frame = bytes((1, 6, 0xB4, 0x85, crc >> 8, crc & 0xFF, 0xFF, 0xFF))
            self.assertIn(crc_frame, self.lib.lin_tx)
            with log_file.open(encoding="utf-8", newline="") as stream:
                log_rows = list(csv.reader(stream))
            self.assertEqual(log_rows[0][:4], ["elapsed_s", "stage", "direction", "lin_id"])
            self.assertTrue(any("complete" in row for row in log_rows))

    def test_lin_upgrade_chunks_partial_final_block_and_advances_poll_index(self):
        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "two_blocks.bin"
            tail = bytes(range(80))
            image = bytes(range(256)) + tail
            firmware.write_bytes(image)
            result = self.device.lin_upgrade(
                0, firmware, frame_interval_ms=0, log_file=Path(directory) / "capture.csv")

            self.assertEqual((result["bytes"], result["blocks"]), (336, 2))
            poll_frames = [frame for frame in self.lib.lin_tx
                           if frame[:4] == bytes((1, 6, 0xB4, 0x03))]
            self.assertEqual([frame[5:7] for frame in poll_frames],
                             [b"\x00\x00", b"\x00\x01"])
            final_start = self.lib.lin_tx.index(bytes.fromhex("01 10 52 B4 C4 00 01 02"))
            final_frames = self.lib.lin_tx[final_start:-3]
            self.assertEqual(len(final_frames), 14)
            self.assertEqual(final_frames[0][5:] + b"".join(f[2:] for f in final_frames[1:]), tail + b"\xff")
            final_block_crc = binascii.crc_hqx(tail, 0)
            self.assertEqual(self.lib.lin_tx[-3], bytes((1, 6, 0xB4, 0x85, final_block_crc >> 8,
                                                         final_block_crc & 0xFF, 0xFF, 0xFF)))

    def test_lin_upgrade_tolerates_transient_f2_status_during_poll(self):
        original_master_write = self.lib.LIN_EX_MasterWrite
        injected = {"done": False}

        def master_write_with_transient_f2(handle, channel, frame_id, data, length, checksum):
            payload = bytes(data[:length])
            result = original_master_write(handle, channel, frame_id, data, length, checksum)
            if (not injected["done"] and len(payload) >= 4 and
                    payload[2] == 0xB4 and payload[3] == 0x03 and self.lib.lin_rx):
                # Replace the first poll response (F4) with a transient F2 frame.
                self.lib.lin_rx[-1] = bytes((1, 6, 0xF2, 0x55, 1, 2, 0, 0))
                injected["done"] = True
            return result

        self.lib.LIN_EX_MasterWrite = master_write_with_transient_f2

        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(range(256)))
            result = self.device.lin_upgrade(
                0, firmware, send_id=0, receive_id=1, enhanced_checksum=True,
                frame_interval_ms=0, node=1, firmware_type="APP", log_file=Path(directory) / "capture.csv")

            self.assertEqual((result["bytes"], result["blocks"]), (256, 1))
            self.assertTrue(injected["done"])

    def test_lin_upgrade_accepts_already_in_bootloader_probe(self):
        original_master_write = self.lib.LIN_EX_MasterWrite
        forced_boot_probe = {"done": False}

        def master_write_with_boot_probe_55(handle, channel, frame_id, data, length, checksum):
            payload = bytes(data[:length])
            result = original_master_write(handle, channel, frame_id, data, length, checksum)
            if (not forced_boot_probe["done"] and len(payload) >= 4 and
                    payload[2] == 0xB2 and self.lib.lin_rx):
                # Make the first boot probe look like ECU already in bootloader.
                self.lib.lin_rx[-1] = bytes((1, 6, 0xF2, 0x55, 1, 2, 0, 0))
                forced_boot_probe["done"] = True
            return result

        self.lib.LIN_EX_MasterWrite = master_write_with_boot_probe_55

        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(range(256)))
            result = self.device.lin_upgrade(
                0, firmware, send_id=0, receive_id=1, enhanced_checksum=True,
                frame_interval_ms=0, node=1, firmware_type="APP", log_file=Path(directory) / "capture.csv")

            self.assertEqual((result["bytes"], result["blocks"]), (256, 1))
            self.assertTrue(forced_boot_probe["done"])
            self.assertFalse(any(frame[2] == 0xB3 for frame in self.lib.lin_tx))

    def test_lin_upgrade_sends_init_before_the_first_poll(self):
        original_master_write = self.lib.LIN_EX_MasterWrite
        state = {"init_seen": False}

        def master_write_with_poll_stall(handle, channel, frame_id, data, length, checksum):
            payload = bytes(data[:length])
            result = original_master_write(handle, channel, frame_id, data, length, checksum)
            if len(payload) >= 4 and payload[2] == 0xB4 and payload[3] == 0x42:
                state["init_seen"] = True
            if (len(payload) >= 4 and payload[2] == 0xB4 and payload[3] == 0x03 and
                    not state["init_seen"] and self.lib.lin_rx):
                self.fail("Windows sequence sends init before the first poll")
            return result

        self.lib.LIN_EX_MasterWrite = master_write_with_poll_stall

        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(range(256)))
            result = self.device.lin_upgrade(
                0, firmware, send_id=0, receive_id=1, enhanced_checksum=True,
                frame_interval_ms=0, node=1, firmware_type="APP", log_file=Path(directory) / "capture.csv")

            self.assertEqual((result["bytes"], result["blocks"]), (256, 1))
            self.assertTrue(state["init_seen"])
            self.assertTrue(any(frame[2:4] == b"\xB4\x42" for frame in self.lib.lin_tx))

    def test_lin_upgrade_tolerates_empty_poll_read(self):
        original_master_read = self.lib.LIN_EX_MasterRead
        injected = {"done": False}

        def master_read_with_empty_once(handle, channel, frame_id, data):
            if (not injected["done"] and self.lib.lin_tx and
                    self.lib.lin_tx[-1][:4] == bytes((1, 6, 0xB4, 0x03))):
                injected["done"] = True
                if self.lib.lin_rx:
                    self.lib.lin_rx.pop(0)
                return 0
            return original_master_read(handle, channel, frame_id, data)

        self.lib.LIN_EX_MasterRead = master_read_with_empty_once

        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(range(256)))
            result = self.device.lin_upgrade(
                0, firmware, send_id=0, receive_id=1, enhanced_checksum=True,
                frame_interval_ms=0, node=1, firmware_type="APP", log_file=Path(directory) / "capture.csv")

            self.assertEqual((result["bytes"], result["blocks"]), (256, 1))
            self.assertTrue(injected["done"])

    def test_lin_upgrade_accepts_f4_status_on_boot_probe(self):
        original_master_write = self.lib.LIN_EX_MasterWrite
        forced = {"done": False}

        def master_write_with_f4_boot_probe(handle, channel, frame_id, data, length, checksum):
            payload = bytes(data[:length])
            result = original_master_write(handle, channel, frame_id, data, length, checksum)
            if (not forced["done"] and len(payload) >= 4 and
                    payload[2] == 0xB2 and self.lib.lin_rx):
                # First boot probe can return F4 status on some devices.
                self.lib.lin_rx[-1] = bytes((1, 6, 0xF4, 0x00, 0xFF, 0xFF, 0xFF, 0xFF))
                forced["done"] = True
            return result

        self.lib.LIN_EX_MasterWrite = master_write_with_f4_boot_probe

        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(range(256)))
            result = self.device.lin_upgrade(
                0, firmware, send_id=0, receive_id=1, enhanced_checksum=True,
                frame_interval_ms=0, node=1, firmware_type="APP", log_file=Path(directory) / "capture.csv")

            self.assertEqual((result["bytes"], result["blocks"]), (256, 1))
            self.assertTrue(forced["done"])

    def test_lin_upgrade_relaxed_mode_does_not_write_firmware_without_initial_reply(self):
        def master_read_always_empty(handle, channel, frame_id, data):
            return 0

        self.lib.LIN_EX_MasterRead = master_read_always_empty

        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(range(256)))
            with self.assertRaisesRegex(TimeoutError, "boot_probe"):
                self.device.lin_upgrade(
                    0, firmware, frame_interval_ms=0, poll_timeout_ms=100,
                    verify_intermediate=False, log_file=Path(directory) / "capture.csv")

            self.assertGreater(len(self.lib.lin_tx), 1)
            self.assertTrue(all(frame[2:4] == b"\xB2\x80" for frame in self.lib.lin_tx))

    def test_lin_upgrade_relaxed_mode_finishes_after_unexpected_crc_reply(self):
        original_read = self.lib.LIN_EX_MasterRead

        def master_read(handle, channel, frame_id, data):
            if self.lib.lin_tx[-1][2:4] == b"\xB4\x85":
                self.lib.lin_rx.clear()
                data[:8] = bytes.fromhex("01 06 86 07 FF FF FF FF")
                return 8
            return original_read(handle, channel, frame_id, data)

        self.lib.LIN_EX_MasterRead = master_read
        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(257))
            log_file = Path(directory) / "capture.csv"
            result = self.device.lin_upgrade(0, firmware, frame_interval_ms=0, poll_timeout_ms=100,
                                             verify_intermediate=False, log_file=log_file)

            self.assertEqual(result["response_warnings"], 2)
            self.assertIn("86 07", log_file.read_text(encoding="utf-8"))
            self.assertEqual([frame[2:4] for frame in self.lib.lin_tx[-2:]], [b"\xB4\x06", b"\xB2\x80"])

    def test_lin_upgrade_relaxed_mode_does_not_ignore_sdk_read_failure(self):
        original_read = self.lib.LIN_EX_MasterRead

        def master_read(handle, channel, frame_id, data):
            if self.lib.lin_tx[-1][2:4] == b"\xB4\x85":
                return -3
            return original_read(handle, channel, frame_id, data)

        self.lib.LIN_EX_MasterRead = master_read
        with tempfile.TemporaryDirectory() as directory:
            firmware = Path(directory) / "app.bin"
            firmware.write_bytes(bytes(256))
            with self.assertRaises(gm.ToomossError) as error:
                self.device.lin_upgrade(0, firmware, frame_interval_ms=0,
                                         verify_intermediate=False, log_file=Path(directory) / "capture.csv")
            self.assertEqual(error.exception.code, -3)
            self.assertEqual(self.lib.lin_tx[-1][2:4], b"\xB4\x85")

    def test_bounds_and_empty_receive(self):
        self.device.start_receive(canfd=True)
        self.assertEqual(self.device.receive_can(canfd=True, timeout_ms=1), [])
        for action in (lambda: self.device.start_receive(2),
                       lambda: self.device.start_pwm_capture(0, 256),
                       lambda: self.device.start_pwm_capture(2, 1),
                       lambda: self.device.receive_can(max_frames=0)):
            with self.assertRaises(ValueError):
                action()


if __name__ == "__main__":
    unittest.main()