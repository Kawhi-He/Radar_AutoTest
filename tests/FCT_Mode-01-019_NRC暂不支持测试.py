# -----------------------------------------------------------------------------
# 修改日期     修改人     修改点
# 2026/12/09   fiona     Add test case for FCT mode exit with negative response
# -----------------------------------------------------------------------------

import pytest
from GenaraApi import lin_uds_send_and_check


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.fct
def FCT_Mode_01_019(lin_bus, lab_config):
    # -------------------- TEST SETUP / 测试准备 --------------------
    case_config = lab_config.get("fct_mode_01_019", {})
    nad = int(case_config.get("nad", 0x6F))
    # Excel 标注NRC暂不支持测试，仍执行断言。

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
        # 请求使用 3C，保留原用例的错误长度 03。
        if not lin_uds_send_and_check(
            lin_bus,
            step_desc="退出FCT模式（否定回复）",
            nad=nad,
            cmd_hex=f"{nad:02X} 03 10 01 FF FF FF FF",
            expected_response=f"{nad:02X} 03 7F 10 31",
            send_desc=f"LIN发送 3C {nad:02X} 03 10 01",
            response_desc="返回否定回复：7F 10 31，进入客户模式失败",
            raw_frame=True,
        ):
            pytest.fail("Customer mode entry negative response verification failed")
    finally:
        # -------------------- TEST CLEAN UP / 恢复环境 --------------------
        # LIN 接收队列由 fixture 清理；不额外切换雷达模式。
        pass
