"""Customer software version number reading via LIN diagnostic.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and get full UDS response.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 3.1 LinReading: software version DID 0xF195 is the legacy dedicated API;
    this case uses DID 0xF189 via generic 0x22 read because the requirement specifies F1 89.
Inputs: Powered radar on flat road (manual precondition), lin_bus fixture.
Returns: None on successful exact match of the 4-byte version; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Read customer software version (DID F189) and verify the exact 4-byte value.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on matching response; raises QaSkillError on transport or assertion failure.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are manual; no automatic power or mode change.
    nad = 0x6F
    timeout_s = 3.0
    expected_version = bytes.fromhex("30 30 30 39")  # data1..data4: "0009"
    expected_response = bytes.fromhex("62 F1 89") + expected_version

    print("Step: 1 - Radar powered on manually; flat road precondition confirmed externally")
    print("Power-on health and road condition are manual preconditions, not verified here")

    # TEST BODY: Send UDS 22 F1 89 and expect exact positive response with 4 data bytes.
    # LIN diagnostic frame uses PID 3C and NAD 7F; exchange handles PID/NAD/PCI.
    print("Step: 2 - Send UDS read DID F189 and expect exact 62 F1 89 30 30 30 39")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex("22 F1 89"),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        expected_response,
        mode="exact",
        label="Step 2: customer software version exact match",
    )
    print(f"Software version response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No state changes, no mode switch, no reset.
    # Operator confirms post-test state externally per approved plan.