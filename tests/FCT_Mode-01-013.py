# -----------------------------------------------------------------------------
# 修改日期     修改人     修改点
# 2026/12/09   fiona     Add test case for distance index with negative response
# -----------------------------------------------------------------------------

import pytest
from GenaraApi import lin_uds_send_and_check


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.fct
def FCT_Mode_01_013(lin_bus, lab_config):
    # -------------------- TEST SETUP / 测试准备 --------------------
    case_config = lab_config.get("fct_mode_01_013", {})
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
        # Excel 实测请求不携带 DATA1。
        if not lin_uds_send_and_check(
            lin_bus,
            step_desc="写入距离索引参数（否定回复）",
            nad=nad,
            cmd_hex=f"{nad:02X} 02 2E 60 01 FF FF FF",
            expected_response=f"{nad:02X} 03 7F 2E 31",
            send_desc=f"LIN发送 3C {nad:02X} 02 2E 60 01",
            response_desc="返回否定回复：7F 2E 31，写入失败",
            raw_frame=True,
        ):
            pytest.fail("Distance index negative response verification failed")
    finally:
        # -------------------- TEST CLEAN UP / 恢复环境 --------------------
        # 预期写入被拒绝；LIN 接收队列由 fixture 清理，不额外切换雷达模式。
        pass
