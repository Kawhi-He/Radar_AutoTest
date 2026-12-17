# -----------------------------------------------------------------------------
# 修改日期     修改人     修改点
# 2026/12/09   fiona     Add test case for exiting FCT mode to customer mode
# -----------------------------------------------------------------------------

import pytest
from GenaraApi import lin_uds_send_and_check


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.fct
def FCT_Mode_01_018(lin_bus, lab_config):
    # -------------------- TEST SETUP / 测试准备 --------------------
    case_config = lab_config.get("fct_mode_01_018", {})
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
        if not lin_uds_send_and_check(
            lin_bus,
            step_desc="退出FCT模式，进入客户模式",
            nad=nad,
            cmd_hex=f"{nad:02X} 02 10 01 FF FF FF FF",
            expected_response=f"{nad:02X} 02 50 01",
            send_desc=f"LIN发送 3C {nad:02X} 02 10 01",
            response_desc="返回肯定回复：50 01，进入客户模式正常",
            raw_frame=True,
        ):
            pytest.fail("Customer mode entry response verification failed")
    finally:
        # -------------------- TEST CLEAN UP / 恢复环境 --------------------
        if not lin_uds_send_and_check(
            lin_bus,
            step_desc="恢复到FCT模式（恢复环境）",
            nad=nad,
            cmd_hex=f"{nad:02X} 06 10 62 52 24 64 59",
            expected_response=f"{nad:02X} 02 50 62",
            send_desc=f"LIN发送 3C {nad:02X} 06 10 62 52 24 64 59",
            response_desc="返回肯定回复：50 62，雷达已恢复到FCT模式",
            raw_frame=True,
        ):
            pytest.fail("FCT mode restoration response verification failed")
