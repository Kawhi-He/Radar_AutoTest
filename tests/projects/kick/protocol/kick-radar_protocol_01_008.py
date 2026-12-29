"""Read DID F194 in FCT mode and verify the negative response 7F 22 31.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.5 lin.enter_fct_mode
  - SKILLS.md 4.7 lin.exchange
  - SKILLS.md 4.8 asserts.assert_response
  - SKILLS.md 4.4 lin.enter_customer_mode
Selected interfaces: lin.enter_fct_mode, lin.exchange, asserts.assert_response, lin.enter_customer_mode.

Inputs: Powered ECU and lin_bus; FCT entry and diagnostic exchange use default allow_state_change=True.
Returns: None on matching negative response; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Enter FCT, send 22 F1 94, and verify the exact negative response 7F 22 31.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success. Raises QaSkillError for transport or assertion failures.
        Matching the negative bytes is a literal check, not business semantics proof.
    Author: Kawhi.He.
    """
    # TEST SETUP: Communication parameters; power-on is a manual precondition.
    nad = 0x6F
    timeout_s = 3.0
    print("Step: 1 - ECU powered on manually; precondition not verified by script")

    # TEST BODY: Enter FCT mode first as required for hardware version DID access.
    print("Step: 2 - Enter FCT mode before reading DID F194")
    lin.enter_fct_mode(lin_bus, nad=nad, timeout_s=timeout_s)

    # Send UDS read request for DID F194 and match exact negative response.
    # Wire frame: 3C 6F 03 22 F1 94; request payload passed to exchange is only UDS bytes.
    print("Step: 3 - Read DID F194; expect exact negative response 7F 22 31")
    response = lin.exchange(
        lin_bus, bytes.fromhex("22 F1 94"), nad=nad, timeout_s=timeout_s,
    )
    asserts.assert_response(
        response, bytes.fromhex("7F 22 31"), mode="exact",
        label="Step 3: exact negative response for DID F194 read",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: Return to customer mode as the approved post-state.
    # Cleanup runs only if the body succeeded; failures stop and leave state for manual review.
    print("Step: 4 - Return to customer mode")
    lin.enter_customer_mode(lin_bus, nad=nad, timeout_s=timeout_s)