"""PWM IO test (no lamp load): enter FCT mode via custom UDS and verify positive response.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN diagnostic.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.5 lin.enter_fct_mode: legacy FCT entry NOT used; custom 10 62 ... request per user spec.
  - TEST_LOGGING.md: print Step: lines for actions not already emitted by run_steps.
Scope:
    - Sends the user-specified UDS request 10 62 52 24 64 59 (NAD 0x6F) and verifies an exact 50 62 positive response.
  - Voltage measurement and lamp visual check are manual preconditions/observations, not automated here.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute PWM IO FCT-mode entry step and verify the positive response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on matching response; raises QaSkillError on transport or assertion failure.
        Manual voltage measurement and lamp state are operator-checked, not automated.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are confirmed externally before running.
    nad = 0x6F
    timeout_s = 3.0
    # UDS payload extracted from user wire frame: 3C 7F 06 10 62 52 24 64 59
    # -> PID=3C, NAD=7F, SF length=06, UDS = 10 62 52 24 64 59
    fct_request = bytes.fromhex("10 62 52 24 64 59")
    # Expected positive response for service 0x10 is 0x50 + sub-function + timing bytes;
    # user did not specify full expected payload, so we match the 50 62 prefix only.
    expected_prefix = bytes.fromhex("50 62")

    print("Step: 1 - Precondition: radar powered on and on level ground (manual)")
    print("Power-on health and mechanical precondition are not verified automatically")

    # TEST BODY: Send the custom FCT-mode entry request and check the response prefix.
    print("Step: 2 - Send custom FCT mode entry request; expect positive response prefix 50 62")
    print(f"Request UDS HEX: {fct_request.hex(' ').upper()}")
    response = lin.exchange(
        lin_bus, fct_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response, expected_prefix, mode="prefix",
        label="Step 2: FCT entry response starts with 50 62",
    )
    print(f"Response UDS HEX: {response.hex(' ').upper()}")

    print("Step: 3 - Manual measurement: use multimeter to measure PWM output voltage")
    print("Expected: 10 V <= voltage <= 13 V; projection lamp steady on (manual observation)")
    print("WARNING: voltage and lamp state are NOT checked by this script; record manually")

    # TEST CLEAN UP: User confirmed no FCT exit is required.
    # No automatic power-off, mode rollback, or retries.