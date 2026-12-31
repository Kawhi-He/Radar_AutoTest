"""FCT mode entry verification via LIN diagnostic session control.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send arbitrary UDS request over LIN diagnostic
  - SKILLS.md 4.8 asserts.assert_response: prefix byte matching
  - SKILLS.md 4.5 lin.enter_customer_mode: legacy mode switch for cleanup
Inputs: Powered ECU and lin_bus fixture; state change uses default allow_state_change=True.
Returns: None on positive 50 62 prefix response; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Enter FCT mode with 10 62 subfunction and verify 50 62 positive response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on matching response; raises QaSkillError for transport or assertion failures.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are verified manually by the operator.
    nad = 0x6F
    timeout_s = 3.0
    fct_request = bytes.fromhex("10 62 52 24 64 59")
    expected_prefix = bytes.fromhex("50 62")

    # TEST BODY: Step 1 is an external manual precondition.
    print("Step: 1 - Radar power-on is performed manually by the operator")
    print("Power-on health and level ground precondition are not verified automatically")

    # Step 2: Send diagnostic session control request and match positive prefix.
    print("Step: 2 - Send FCT mode entry request and expect 50 62 positive prefix")
    response = lin.exchange(
        lin_bus, fct_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response, expected_prefix, mode="prefix",
        label="Step 2: FCT mode positive response starts with 50 62",
    )
    print(f"FCT mode response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: Return to customer mode per approved risk review.
    print("Step: 3 - Restore customer mode per approved cleanup plan")
    lin.enter_customer_mode(lin_bus, nad=nad, timeout_s=timeout_s)