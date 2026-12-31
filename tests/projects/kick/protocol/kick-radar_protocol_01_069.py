"""Product SN write with negative response verification using LIN diagnostic.

Knowledge base check date: 2026-12-28.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and get full response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 2.1 lin_activation fixture: Kick LDF FM_Normal_LHZCU_LIN8 six-slot schedule with 10s warm-up.
Selected interface: lin.exchange + asserts.assert_response (exact match for the negative response).

Inputs: Powered radar, lin_bus and lin_activation fixtures; write request is approved by operator.
Returns: None on exact negative response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation):
    """Execute SN write request and verify the exact negative response.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
        lin_activation: Completed 10-second radar warm-up; remains active
            through the test.
    Returns:
        None on matching the approved negative response; raises QaSkillError
        for transport or assertion failures.
    Author: Kawhi.He.
    """
    # TEST SETUP: Validate static parameters; power and wiring are preconditions.
    nad = 0x6F
    timeout_s = 3.0
    # UDS request: 2E F1 8C + 21 data bytes (01..21 per user answer).
    write_request = bytes.fromhex(
        "2E F1 8C "
        "01 02 03 04 05 06 07 08 09 10 11 12 13 14 15 16 17 18 19 20 21"
    )
    # Expected exact negative UDS response: 7F 2E 13.
    expected_response = bytes.fromhex("7F 2E 13")

    # TEST BODY: The lin_activation fixture has already warmed up the radar.
    print("Step: 1 - Radar power-on and 10s warm-up completed by lin_activation")
    print("Precondition 'flat road surface' requires external confirmation")

    print("Step: 2 - Send SN write request (2E F1 8C + 21 data bytes)")
    print(f"UDS request HEX: {write_request.hex(' ').upper()}")
    response = lin.exchange(
        lin_bus, write_request, nad=nad, timeout_s=timeout_s,
    )
    print(f"UDS response HEX: {response.hex(' ').upper()}")

    print("Step: 3 - Verify exact negative response 7F 2E 13")
    print("WARNING: matching the negative bytes only verifies the literal "
          "response content; it does not independently prove the write "
          "was rejected for a specific business reason")
    asserts.assert_response(
        response, expected_response, mode="exact",
        label="Step 3: exact negative response 7F 2E 13",
    )

    # TEST CLEAN UP: No state restoration; operator confirmed no recovery needed.
    # The lin_bus fixture handles queue cleanup; lin_activation stops after test.