"""Exit EOL calibration mode and enter customer mode.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.4 lin.enter_customer_mode (legacy business API, 10 01 entry)
  - SKILLS.md 4.7 lin.exchange (generic UDS exchange)
  - SKILLS.md 4.8 asserts.assert_response (exact byte matching)
  - SKILLS.md 2.1 lin_bus fixture (framework-managed session)

Inputs: Powered radar ECU on LIN with NAD=0x6F; operator confirms preconditions.
Returns: None on exact positive response match; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send UDS 10 01 and verify the exact 50 01 positive response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close here.
    Returns:
        None on matching response; raises QaSkillError on transport or
        assertion failure. Entering customer mode is a state change that
        requires manual risk review before execution.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are verified manually by the operator.
    nad = 0x6F
    timeout_s = 3.0
    print("Step: 1 - Radar powered and LIN bus ready (manual precondition)")
    print("Preconditions: flat road, radar powered-on, LIN wiring confirmed")
    print("Power-on health and road condition are not automatically verified")

    # TEST BODY: Send UDS DiagnosticSessionControl defaultSession (10 01).
    # LIN diagnostic frame uses PID 3C and NAD 7F; the exchange API
    # handles NAD, PID and PCI, so we pass only the UDS payload.
    print("Step: 2 - Send UDS 10 01 to enter customer (default) mode")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex("10 01"),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        bytes.fromhex("50 01"),
        mode="exact",
        label="Step 2: exact positive response 50 01 for customer mode entry",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No additional rollback; target state is customer mode.
    # If the session becomes unhealthy the fixture handles queue teardown.