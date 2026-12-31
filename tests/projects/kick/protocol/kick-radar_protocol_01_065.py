"""Radar projection lamp calibration negative response test via LIN diagnostic.

Knowledge base check date: 2026-12-28.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request over LIN diagnostic, return full UDS bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 3.4: NRC 0x78 is returned as-is; no automatic wait for final response.
  - SKILLS.md 2.1: lin_bus fixture manages session; test does not open/close it.
Profile: Generic UDS diagnostic using lin.exchange + assert_response.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send 31 03 F0 00 routine control and verify the requested 7F 31 78 negative response.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on exact match of the requested negative response bytes.
        Matching 7F 31 78 only proves the literal bytes appear; it does not
        prove the request was rejected by a standard business rule.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed; no automatic power control.
    nad = 0x6F
    timeout_s = 3.0
    request_hex = "31 03 F0 00"
    expected_hex = "7F 31 78"

    print("Step: 1 - Precondition: radar powered on and on flat road")
    print("Power-on state and flat-road placement are manual preconditions; "
          "not automatically verified")

    # TEST BODY: Send the routine control UDS request and match the literal response.
    # Wire request: 3C 7F 04 31 03 F0 00 FF (single frame; payload padded by driver).
    print("Step: 2 - Send routine control 31 03 F0 00; expect negative 7F 31 78")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=False,
    )
    print(f"Response HEX: {response.hex(' ').upper()}")
    print("WARNING: NRC 0x78 (requestCorrectlyReceived-ResponsePending) is returned "
          "as-is; the Skill does not automatically wait for a final response. "
          "This match only verifies the literal bytes, not a permanent rejection.")
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: exact negative response 7F 31 78",
    )

    # TEST CLEAN UP: No state rollback or retry.
    # The fixture drains the LIN queue; operator handles any post-test state.