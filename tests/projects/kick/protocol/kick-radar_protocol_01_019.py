"""Exit FCT mode and enter customer mode via LIN diagnostic.

Knowledge base date: 2026-12-21.
Skill references:
  - SKILLS.md 4.4 lin.enter_customer_mode (legacy business API, 10 01 entry, exact positive response)
  - SKILLS.md 4.7 lin.exchange (generic UDS exchange, returns full UDS bytes)
  - SKILLS.md 4.8 asserts.assert_response (exact byte match)
  - SKILLS.md 2.1 lin_bus fixture (framework-managed session, no raw frame access)

Inputs: Powered ECU on LIN; operator confirms pre-FCT state externally.
Returns: None on exact positive response; raises QaSkillError on mismatch or transport failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send UDS 10 01 and verify the exact 50 01 positive response.

    Args:
        lin_bus: Framework-owned LIN session; do not open/close here.
    Returns:
        None on matching response; raises QaSkillError for any failure.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed.
    nad = 0x6F
    timeout_s = 3.0
    print("Step: 1 - Precondition: radar powered on and on flat road")
    print("Power-on state and road condition are manual preconditions, not verified automatically")

    # TEST BODY: Send diagnostic session control (10 01 = default/customer mode).
    # Wire frame: 3C 7F 02 10 01; the exchange API handles PID/NAD/PCI automatically.
    print("Step: 2 - Send UDS 10 01 to enter customer mode")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex("10 01"),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )

    # Expected positive response: 50 01 (full UDS; wire 3D 7F 02 50 01).
    print("Step: 3 - Verify exact positive response 50 01")
    asserts.assert_response(
        response,
        bytes.fromhex("50 01"),
        mode="exact",
        label="Step 3: customer mode entry positive response",
    )

    # TEST CLEAN UP: No additional rollback; mode change is the intended outcome.
    # If a return-to-FCT plan is required, it must be added as an approved explicit step.