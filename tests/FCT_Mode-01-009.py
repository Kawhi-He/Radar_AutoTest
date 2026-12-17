# -----------------------------------------------------------------------------
# 修改日期     修改人     修改点
# 2026/12/09   fiona     Add test case for SN write with negative response
# -----------------------------------------------------------------------------

import pytest
from GenaraApi import lin_uds_send_and_check, lin_uds_send_and_receive


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.fct
def FCT_Mode_01_009(lin_bus, lab_config):
    # -------------------- TEST SETUP / 测试准备 --------------------
    case_config = lab_config.get("fct_mode_01_009", {})
    nad = int(case_config.get("nad", 0x6F))
    try:
        if not lin_uds_send_and_check(
            lin_bus,
            step_desc="退出FCT模式，进入客户模式（测试准备）",
            nad=nad,
            cmd_hex=f"{nad:02X} 02 10 01 FF FF FF FF",
            expected_response=f"{nad:02X} 02 50 01",
            send_desc=f"LIN发送 3C {nad:02X} 02 10 01",
            response_desc="返回肯定回复：50 01，进入客户模式正常",
            raw_frame=True,
        ):
            pytest.fail("Customer mode entry response verification failed")

        sn_response = lin_uds_send_and_receive(
            lin_bus,
            step_desc="读取当前设备SN，作为写入测试数据（测试准备）",
            nad=nad,
            cmd_hex=f"{nad:02X} 03 22 F1 00 FF FF FF",
            expected_response=f"{nad:02X} 10 1A 62 F1 00",
            send_desc=f"LIN发送 3C {nad:02X} 03 22 F1 00",
            response_desc="返回肯定回复：62 F1 00 data1~23，保存当前设备SN",
            raw_frame=True,
        )
        if sn_response is None:
            pytest.fail("SN read response verification failed")
        if len(sn_response) != 26 or not sn_response.startswith(b"\x62\xF1\x00"):
            pytest.fail("写入SN前停止：本次读取的SN响应必须包含62 F1 00及完整23字节SN")
        sn_data = sn_response[3:]

        # -------------------- TEST BODY / 测试执行 --------------------
        # Excel 标注当前仅支持写SN否定响应，写入数据使用本次读取的原SN。
        print("\nStep: 写入原SN（否定回复校验）")
        command = b"\x2E\xF1\x00" + sn_data
        print(f"\nUDS Send: {command.hex(' ').upper()}")
        response = lin_bus.device.lin_uds_request(
            lin_bus.lin_channel, command, nad=nad,
            timeout_ms=int(case_config.get("timeout_ms", 1000)),
        )
        print(f"UDS Receive: {response.hex(' ').upper()}")
        passed = response == b"\x7F\x2E\x13"
        print("\nVerify: [OK] PASS" if passed else "\nVerify: [FAIL] FAIL")
        print(f"  Expected: 7F 2E 13 (LIN: 3D {nad:02X} 03 7F 2E 13)")
        if not passed:
            print("  Result:   返回值不符合预期的写SN否定响应，校验失败")
            pytest.fail("SN write negative response verification failed: expected 7F 2E 13")
        print("  Result:   非FCT模式下写入SN被拒绝，符合预期，否定响应校验通过")
    finally:
        # -------------------- TEST CLEAN UP / 恢复环境 --------------------
        # 预期写SN被拒绝；LIN 接收队列由 fixture 清理。
        # 写入仅使用本次读取的原始SN，不使用固定配置或其他设备的SN。
        pass
