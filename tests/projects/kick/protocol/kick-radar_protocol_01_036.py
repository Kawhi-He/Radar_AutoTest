"""Read hardware version DID F193 and verify exact 3-byte value 48 30 34.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange for generic UDS request/response.
  - SKILLS.md 4.8 asserts.assert_response for exact byte matching with length.
  - SKILLS.md 4.2 lin.read_hardware_version is available but not used here
    because the requirement specifies the exact wire request 22 F1 93 and
    the exact positive response payload, so the generic exchange path is used.
Inputs: Powered ECU on LIN bus; operator confirms external power-on.
Returns: None on exact match of 62 F1 93 48 30 34; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute the approved hardware version read and verify exact bytes.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success. Raises QaSkillError for transport or assertion failure.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed.
    nad = 0x6F
    timeout_s = 3.0
    expected_response = bytes.fromhex("62 F1 93 48 30 34")

    # TEST BODY: Power-on is manual; send the UDS read and verify exact response.
    print("Step: 1 - Radar power-on is performed manually, not by script")
    print("Power-on health is a manual precondition, not verified here")

    print("Step: 2 - Send UDS 22 F1 93 and expect exact 62 F1 93 48 30 34")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex("22 F1 93"),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        expected_response,
        mode="exact",
        length=6,
        label="Step 2: hardware version exact positive response",
    )
    print(f"Hardware version response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No mode changes, no power control, no retries.
    # Operator handles any unexpected state per approved recovery plan.