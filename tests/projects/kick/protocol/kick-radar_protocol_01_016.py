"""Read radar target data DID 6000 and verify the requested negative response.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: sends UDS request, returns full UDS response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match mode.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session.
Scope: Send 22 F1 00? No, send 22 60 00 (DID 6000) and expect exact 7F 22 31.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute the FCT negative read test for DID 6000 radar target data.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on exact negative response match; raises QaSkillError otherwise.
        Matching 7F 22 31 is a byte-level check, not a semantic interpretation.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are verified externally by the operator.
    nad = 0x6F
    timeout_s = 3.0
    request_hex = "22 60 00"
    expected_hex = "7F 22 31"

    print("Step: 1 - Precondition: radar powered on and on flat road")
    print("Power-on state and road condition are manual preconditions, not verified automatically")

    # TEST BODY: Send the UDS read request and match the exact negative response.
    print("Step: 2 - Send UDS read DID 6000 request and expect negative response 7F 22 31")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
    )
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: exact negative response 7F 22 31 for DID 6000 read",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No state changes, no power control, no retries.
    # Operator handles any unexpected ECU state per approved recovery plan.