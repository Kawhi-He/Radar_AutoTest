"""Enter dark box calibration mode via LIN diagnostic and verify positive response.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request over LIN diagnostic, auto SF/MF framing.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match for UDS response.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed session, no manual open/close.
Inputs: Powered ECU on bench (manual), lin_bus fixture, NAD=0x6F, 3.0s budget.
Returns: None on exact positive response match; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send 10 61 service request and verify the exact positive UDS response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on matching 50 61 positive response; raises QaSkillError on
        transport error or response mismatch.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are manual; no automatic power or mode rollback.
    nad = 0x6F
    timeout_s = 3.0
    # UDS request extracted from wire frame 3C 7F 06 10 61 52 24 64 59:
    # PCI length = 6, service = 0x10, sub-function = 0x61, data = 52 24 64 59.
    request_hex = "10 61 52 24 64 59"
    # Expected UDS positive response extracted from wire frame 3D 7F 02 50 61:
    # PCI length = 2, response service = 0x50, sub-function echo = 0x61.
    expected_hex = "50 61"

    # TEST BODY
    print("Step: 1 - ECU powered and awakened manually (precondition)")
    print("Power-on and wake-up are manual preconditions; not verified here")

    print("Step: 2 - Send dark box calibration mode entry request")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: positive response 50 61 for dark box calibration mode",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No automatic mode exit per approved requirement.
    # Operator manages post-test state according to external recovery plan.