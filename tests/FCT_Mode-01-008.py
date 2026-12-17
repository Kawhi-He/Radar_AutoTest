# -----------------------------------------------------------------------------
# 修改日期     修改人     修改点
# 2026/12/09   fiona     Add FCT SN write/readback test with original SN restoration
# -----------------------------------------------------------------------------

from secrets import token_bytes

import pytest
from GenaraApi import lin_uds_send_and_check, lin_uds_send_and_receive


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.fct
def FCT_Mode_01_008(lin_bus, lab_config):
    # -------------------- TEST SETUP / 测试准备 --------------------
    case_config = lab_config.get("fct_mode_01_008", {})
    nad = int(case_config.get("nad", 0x6F))
    timeout_ms = int(case_config.get("timeout_ms", 1000))
    write_attempted = False
    original_sn = b""

    try:
        if not lin_uds_send_and_check(
            lin_bus,
            step_desc="进入FCT模式（测试准备）",
            nad=nad,
            cmd_hex=f"{nad:02X} 06 10 62 52 24 64 59",
            expected_response=f"{nad:02X} 02 50 62",
            send_desc=f"LIN发送 3C {nad:02X} 06 10 62 52 24 64 59",
            response_desc="返回肯定回复：50 62，雷达进入FCT模式",
            raw_frame=True,
        ):
            pytest.fail("FCT mode entry response verification failed")

        original_response = lin_uds_send_and_receive(
            lin_bus,
            step_desc="读取并保存当前设备原SN（测试准备）",
            nad=nad,
            cmd_hex=f"{nad:02X} 03 22 F1 00 FF FF FF",
            expected_response=f"{nad:02X} 10 1A 62 F1 00",
            send_desc=f"LIN发送 3C {nad:02X} 03 22 F1 00",
            response_desc="返回肯定回复：62 F1 00 data1~23，保存原SN用于恢复",
            raw_frame=True,
        )
        if original_response is None:
            pytest.fail("Original SN read response verification failed; no write attempted")
        if len(original_response) != 26 or not original_response.startswith(b"\x62\xF1\x00"):
            pytest.fail("Original SN response must contain 62 F1 00 and exactly 23 SN bytes")
        original_sn = original_response[3:]
        print(f"  [Original SN HEX] {original_sn.hex(' ').upper()}")

        # -------------------- TEST BODY / 测试执行 --------------------
        test_sn = token_bytes(23)
        if test_sn == original_sn:
            test_sn = bytes([test_sn[0] ^ 0x01]) + test_sn[1:]
        print("\nStep: 随机写入23字节测试SN（肯定回复校验）")
        command = b"\x2E\xF1\x00" + test_sn
        print(f"UDS Send: {command.hex(' ').upper()}")
        write_attempted = True
        response = lin_bus.device.lin_uds_request(
            lin_bus.lin_channel, command, nad=nad, timeout_ms=timeout_ms,
        )
        print(f"UDS Receive: {response.hex(' ').upper()}")
        passed = response == b"\x6E\xF1\x00"
        print("\nVerify: [OK] PASS" if passed else "\nVerify: [FAIL] FAIL")
        print(f"  Expected: 6E F1 00 (LIN: 3D {nad:02X} 03 6E F1 00)")
        if not passed:
            pytest.fail("Test SN write response must be 6E F1 00")
        print("  Result:   测试SN写入肯定响应校验通过")

        readback = lin_uds_send_and_receive(
            lin_bus,
            step_desc="读回并核对随机写入的测试SN",
            nad=nad,
            cmd_hex=f"{nad:02X} 03 22 F1 00 FF FF FF",
            expected_response=f"{nad:02X} 10 1A 62 F1 00",
            send_desc=f"LIN发送 3C {nad:02X} 03 22 F1 00",
            raw_frame=True,
        )
        passed = readback == b"\x62\xF1\x00" + test_sn
        print("\nSN Readback Verify: [OK] PASS" if passed else "\nSN Readback Verify: [FAIL] FAIL")
        print(f"  Expected SN HEX: {test_sn.hex(' ').upper()}")
        if not passed:
            pytest.fail("Test SN readback does not match the random SN written")
        print("  Result:   测试SN读回数据与本次写入的23字节完全一致")
    finally:
        # -------------------- TEST CLEAN UP / 恢复环境 --------------------
        if write_attempted:
            print("\nStep: 恢复当前设备原SN（恢复环境）")
            command = b"\x2E\xF1\x00" + original_sn
            print(f"UDS Send: {command.hex(' ').upper()}")
            response = lin_bus.device.lin_uds_request(
                lin_bus.lin_channel, command, nad=nad, timeout_ms=timeout_ms,
            )
            print(f"UDS Receive: {response.hex(' ').upper()}")
            passed = response == b"\x6E\xF1\x00"
            print("\nRestore Verify: [OK] PASS" if passed else "\nRestore Verify: [FAIL] FAIL")
            print(f"  Expected: 6E F1 00 (LIN: 3D {nad:02X} 03 6E F1 00)")
            if not passed:
                pytest.fail("Original SN restoration response verification failed; check device SN")

            restored = lin_uds_send_and_receive(
                lin_bus,
                step_desc="读回并核对已恢复的原SN（恢复环境）",
                nad=nad,
                cmd_hex=f"{nad:02X} 03 22 F1 00 FF FF FF",
                expected_response=f"{nad:02X} 10 1A 62 F1 00",
                send_desc=f"LIN发送 3C {nad:02X} 03 22 F1 00",
                raw_frame=True,
            )
            passed = restored == b"\x62\xF1\x00" + original_sn
            print("\nRestore SN Verify: [OK] PASS" if passed else "\nRestore SN Verify: [FAIL] FAIL")
            print(f"  Expected Original SN HEX: {original_sn.hex(' ').upper()}")
            if not passed:
                pytest.fail("Original SN restoration readback mismatch; check device SN")
            print("  Result:   原SN已恢复，读回数据与本次保存的原SN完全一致")
        else:
            print("\nRestore: 未尝试写入SN，无需恢复SN；LIN接收队列由fixture清理")
