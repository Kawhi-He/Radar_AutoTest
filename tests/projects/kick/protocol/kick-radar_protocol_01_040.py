"""LIN diagnostic read DID 0xF197 with approved exact data bytes.

Knowledge base check date: 2026-12-21
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and get full UDS response
  - SKILLS.md 4.8 asserts.assert_response: exact byte match with length constraint
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session
  - SKILLS.md 8 logging: print Step: for approved steps, no fake TX/RX
Inputs: Powered ECU and lin_bus; read request is SID 0x22 (read).
Returns: None on exact positive response match; raises QaSkillError on failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Read DID 0xF197 and verify the exact positive response bytes.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on success; raises QaSkillError for transport or assertion errors.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are confirmed externally.
    nad = 0x6F
    timeout_s = 3.0
    expected_response = bytes.fromhex(
        "62 F1 97 56 49 50 20 20 20 20 20 20 20 20 20 20"
    )

    # TEST BODY: Send UDS read request and match exact response.
    print("Step: 1 - Radar power-on is a manual precondition, not automated")
    print("Operator must confirm ECU is powered and LIN wiring is ready")

    print("Step: 2 - Read DID 0xF197 and verify exact positive response")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex("22 F1 97"),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        expected_response,
        mode="exact",
        length=16,
        label="Step 2: DID 0xF197 exact positive response (3 bytes header + 13 bytes data)",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No state changes; fixture handles queue cleanup.
    # No automatic power-off or mode restoration is performed.