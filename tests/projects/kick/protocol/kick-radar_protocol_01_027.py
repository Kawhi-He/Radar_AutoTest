"""Enter dark box calibration mode and verify the requested negative response.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: sends UDS request over LIN diagnostic, returns full UDS bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match for UDS response.
  - SKILLS.md 3.4: exchange returns first complete UDS response including negative response as-is.
Selected interface: lin.exchange + asserts.assert_response (exact mode).

Inputs: Powered radar ECU and lin_bus fixture; 10 61 request is state-changing and
requires manual risk review before execution.
Returns: None on exact negative response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send 10 61 52 24 64 51 and verify exact 7F 10 31 negative response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on matching response; raises QaSkillError for transport or assertion failures.
        Matching the negative bytes only verifies the literal response content,
        not whether the rejection reason is standard or business-specific.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed; no automatic power control.
    nad = 0x7F
    timeout_s = 3.0
    # UDS payload extracted from wire frame 3C 7F 04 10 61 52 24 64 51:
    #   NAD=7F, PCI=04 (SF, length=4), UDS = 10 61 52 24 64 51 (6 bytes).
    request_hex = "10 61 52 24 64 51"
    # Expected complete UDS negative response from wire frame 3D 7F 03 7F 10 31:
    #   NAD=7F, PCI=03 (SF, length=3), UDS = 7F 10 31 (3 bytes).
    expected_hex = "7F 10 31"

    # TEST BODY
    print("Step: 1 - Radar powered and awakened; external precondition")
    print("Power-on health is verified manually, not automatically checked")

    print("Step: 2 - Send diagnostic session control request 10 61 52 24 64 51")
    print("WARNING: this is a state-changing request (SID 0x10); "
          "manual risk review is required before running on real hardware")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
    )

    print("Step: 3 - Verify exact negative response 7F 10 31")
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 3: exact negative response for dark box calibration mode entry",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No automatic mode rollback or power control.
    # Operator handles any state changes according to an approved recovery plan.