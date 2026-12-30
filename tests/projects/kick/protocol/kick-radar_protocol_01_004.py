"""FCT mode entry negative response verification using LIN diagnostic.

Knowledge base check date: 2026-12-21
Skill references:
  - SKILLS.md 4.7 lin.exchange: send arbitrary UDS request over LIN diagnostic
  - SKILLS.md 4.8 asserts.assert_response: exact byte match for negative response
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session
Inputs: Powered ECU and lin_bus fixture; state-changing request uses default allow_state_change=True.
Returns: None on exact negative response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Verify that the 10 62 52 24 64 57 request returns 7F 10 31.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on matching the exact negative response bytes.
        Matching 7F 10 31 is literal byte comparison, not automatic
        interpretation of NRC semantics or proof of standard rejection.
    Author: Kawhi.He.
    """
    # TEST SETUP: Use default NAD and timeout per reviewed configuration.
    nad = 0x7F
    timeout_s = 3.0
    # UDS request extracted from LIN frame 3C 7F 06 10 62 52 24 64 57:
    # PCI length is 6 bytes; UDS payload = 10 62 52 24 64 57.
    request_hex = "10 62 52 24 64 57"
    # Expected complete UDS negative response extracted from 3D 7F 03 7F 10 31:
    # PCI length is 3 bytes; UDS payload = 7F 10 31.
    expected_hex = "7F 10 31"

    # TEST BODY: Preconditions are manual; no automatic power control.
    print("Step: 1 - Radar powered on manually; precondition verified externally")
    print("Power-on health and flat-road placement are manual preconditions, not verified here")

    print("Step: 2 - Send FCT mode entry request and expect exact negative response 7F 10 31")
    print(f"Request UDS HEX: {request_hex}")
    print(f"Expected UDS HEX: {expected_hex}")
    print("WARNING: response matching is literal byte comparison only; "
          "NRC 0x31 meaning is not automatically interpreted or validated")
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
        label="Step 2: exact negative response 7F 10 31",
    )
    print(f"Actual response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No mode rollback or automatic recovery.
    # Operator handles any state changes using an approved recovery plan.