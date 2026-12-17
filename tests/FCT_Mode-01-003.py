# -----------------------------------------------------------------------------
# 修改日期     修改人     修改点
# 2026/12/09   fiona     Add test case for reading DID F195 (software version)
# -----------------------------------------------------------------------------

import pytest
from GenaraApi import lin_uds_send_and_check


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.fct
def FCT_Mode_01_003(lin_bus, lab_config):
    # -------------------- TEST SETUP / 测试准备 --------------------
    case_config = lab_config.get("fct_mode_01_003", {})

    # -------------------- TEST BODY / 测试执行 --------------------
    try:
        if not lin_uds_send_and_check(
            lin_bus,
            step_desc="读取 DID F195（软件版本号）",
            nad=int(case_config.get("nad", 0x6F)),
            cmd_hex="03 22 F1 95",
            expected_response="6F 10 43 62 F1 95",
            send_desc="LIN发送 3C 6F 03 22 F1 95",
            response_desc="返回肯定回复：3D 6F 10 43 62 F1 95 data1~64",
        ):
            pytest.fail("Response verification failed")
    finally:
        # -------------------- TEST CLEAN UP / 恢复环境 --------------------
        # 本用例只读，无需额外恢复；LIN 接收队列由 fixture 清理。
        pass
