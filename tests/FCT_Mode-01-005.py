# -----------------------------------------------------------------------------
# 修改日期     修改人     修改点
# 2026/12/09   fiona     Add test case for reading DID F193 (hardware version)
# -----------------------------------------------------------------------------

import pytest
from GenaraApi import lin_uds_send_and_check, lin_uds_send_and_receive


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.fct
def FCT_Mode_01_005(lin_bus, lab_config):
    # -------------------- TEST SETUP / 测试准备 --------------------
    case_config = lab_config.get("fct_mode_01_005", {})
    nad = int(case_config.get("nad", 0x6F))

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

        # -------------------- TEST BODY / 测试执行 --------------------
        version_response = lin_uds_send_and_receive(
            lin_bus,
            step_desc="硬件版本号读取",
            nad=nad,
            cmd_hex=f"{nad:02X} 03 22 F1 93 FF FF FF",
            expected_response=f"{nad:02X} 06 62 F1 93",
            send_desc=f"LIN发送 3C {nad:02X} 03 22 F1 93",
            response_desc="返回肯定回复：62 F1 93 data1~3，读取硬件版本号",
            raw_frame=True,
        )
        if version_response is None:
            pytest.fail("Hardware version response verification failed")

        version_data = version_response[3:]
        print(f"  UDS Response: {version_response.hex(' ').upper()}")
        print(f"  [Hardware Version HEX] {version_data.hex(' ').upper()}")
        passed = len(version_response) == 6 and version_response.startswith(b"\x62\xF1\x93")
        print("\nHardware Version Verify: [OK] PASS" if passed else "\nHardware Version Verify: [FAIL] FAIL")
        print("  Expected: 62 F1 93 + 3 bytes of hardware version data")
        print(f"  Actual:   {len(version_data)} bytes of hardware version data")
        if not passed:
            print("  Result:   硬件版本响应不完整或格式错误，校验失败")
            pytest.fail("Hardware version response must contain 62 F1 93 and exactly 3 data bytes")
        version_text = version_data.decode("ascii") if all(0x20 <= byte <= 0x7E for byte in version_data) else repr(version_data)
        print(f"  [Hardware Version] {version_text}")
        print("  Result:   肯定响应及完整3字节硬件版本数据校验通过")
    finally:
        # -------------------- TEST CLEAN UP / 恢复环境 --------------------
        # 本用例只读；LIN 接收队列由 fixture 清理，不额外切换雷达模式。
        pass
