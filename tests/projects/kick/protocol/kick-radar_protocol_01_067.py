"""Exit EOL calibration mode and enter customer mode negative response test.

Knowledge base check date: 2026-12-28
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request over LIN diagnostic,
    returns complete UDS response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked
    byte matching for UDS responses.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session.
Inputs: Powered radar ECU on LIN bus; NAD 0x7F, 3.0s timeout.
Returns: None on exact negative response match; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Verify that reading DID 0x6000 returns the specified negative response.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on matching the exact negative response bytes.
        A negative response match does not prove customer mode entry failure
        semantics; it only verifies the literal byte sequence.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed.
    nad = 0x7F
    timeout_s = 3.0
    request_hex = "22 60 00"
    expected_hex = "7F 22 31"

    # TEST BODY: Step 1 is a manual precondition, not an automated action.
    print("Step: 1 - Radar powered and LIN bus ready (manual precondition)")
    print("Power-on health and flat road precondition are not verified here")

    # Wire request: 3C 7F 03 22 60 00 FF FF FF (SF, payload padded by driver)
    print("Step: 2 - Send UDS read DID 6000; expect exact negative response")
    print(f"Request UDS: {request_hex.upper()}")
    print(f"Expected UDS: {expected_hex.upper()}")
    print("WARNING: This is a literal byte match of a negative response; "
          "it does not automatically prove customer mode entry failure "
          "or that DID 6000 is the correct mode-control identifier.")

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
        label="Step 2: exact negative response 7F 22 31",
    )

    print(f"Actual response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No state changes, no mode rollback, no retries.
    # Operator handles any unexpected ECU state per approved recovery plan.