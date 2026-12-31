"""Read product part number via LIN UDS service 22 DID F187.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: sends UDS request, returns full UDS response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.6 asserts.assert_equal: general equality check.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session; no direct device access.

Inputs: Powered radar ECU on LIN bus; NAD=0x6F (111); read DID 0xF187.
Returns: None on exact positive response match; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute product part number read using UDS 22 F187 and verify exact response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success. Raises QaSkillError for transport or assertion failures.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are prepared manually before running this case.
    nad = 0x6F
    timeout_s = 3.0
    request_hex = "22 F1 87"
    expected_hex = "62 F1 87 33 45 52 39 36 32 32 33 35 20 20"

    print("Step: 1 - Radar power-on (manual precondition, not automated)")
    print("Power-on and flat-road placement are external manual preconditions")

    # TEST BODY: Send UDS read request and verify exact positive response.
    print("Step: 2 - Send UDS 22 F1 87 and expect exact positive response with 11 data bytes")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: exact positive response for DID F187 product part number",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No state changes; fixture handles queue drain.
    # No automatic power-off or mode restoration is performed by this script.