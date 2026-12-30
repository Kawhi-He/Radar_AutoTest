"""EOL calibration mode entry negative response verification.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: sends UDS request, returns full UDS response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match mode.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session.
Selected interface: lin.exchange + asserts.assert_response (exact mode).

Inputs: Powered radar ECU and lin_bus fixture; 10 64 diagnostic session request
is approved for execution per manual risk review.
Returns: None on exact negative response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Verify exact negative response 7F 10 31 after EOL mode entry request.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on exact 7F 10 31 match; raises QaSkillError for transport or
        assertion failures. Matching the negative bytes does not prove the
        request was rejected for a specific business reason.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are handled externally.
    # - Radar power-on: manual operation (Skill does not control power).
    # - Flat road condition: environmental requirement, not verified by script.
    nad = 0x7F
    timeout_s = 3.0
    eol_session_request = bytes.fromhex("10 64")
    expected_negative_response = bytes.fromhex("7F 10 31")

    # TEST BODY
    print("Step: 1 - Radar power-on is a manual precondition, not automated")
    print("Flat road environmental condition is not verified by this script")

    print("Step: 2 - Send EOL calibration mode entry request (SID 10 64)")
    print(f"UDS request HEX: {eol_session_request.hex(' ').upper()}")
    response = lin.exchange(
        lin_bus, eol_session_request, nad=nad, timeout_s=timeout_s,
    )
    print(f"UDS response HEX: {response.hex(' ').upper()}")

    print("Step: 3 - Verify exact negative response 7F 10 31")
    print("WARNING: matching the literal negative bytes confirms only that "
          "the received bytes equal 7F 10 31; it does not automatically prove "
          "a specific rejection cause or standard-compliant behavior")
    asserts.assert_response(
        response, expected_negative_response, mode="exact",
        label="EOL mode entry negative response (7F 10 31)",
    )

    # TEST CLEAN UP: No automatic mode rollback or power control.
    # Operator handles any unexpected state changes per approved recovery plan.