"""Read internal software version via LIN diagnostic service 22 F195.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: sends UDS request, returns full UDS response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.3 lin.read_software_version: legacy business API returning LinReading
    with did=0xF195 and data exactly 64 bytes.
  - SKILLS.md 3.1 LinReading: payload is the full reassembled UDS response.
Scope: Reads software version using the standard 22 F195 UDS request and verifies
the positive response structure (62 F1 95 prefix + 64 data bytes, total 67 bytes).
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test_kick_radar_protocol_01_005(lin_bus):
    """Read internal software version and verify positive response structure.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success; raises QaSkillError for transport or assertion failures.
    Author: Kawhi.He.
    """
    # TEST SETUP: Communication parameters; power-on is a manual precondition.
    nad = 0x6F
    timeout_s = 3.0
    request_hex = "22 F1 95"
    expected_prefix_hex = "62 F1 95"
    expected_total_length = 67  # 62 F1 95 + 64 data bytes = 67 bytes UDS payload.

    print("Step: 1 - Radar power-on is a manual precondition, not verified here")
    print("Operator must confirm the ECU is powered and LIN wiring is ready")

    # TEST BODY: Send 22 F195 and validate the positive response structure.
    print("Step: 2 - Send UDS 22 F1 95 and expect positive response 62 F1 95 + 64 bytes")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        bytes.fromhex(expected_prefix_hex),
        mode="prefix",
        length=expected_total_length,
        label="Step 2: positive response starts with 62 F1 95 and total 67 bytes",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")
    print(f"Software version data HEX: {response[3:].hex(' ').upper()}")

    # TEST CLEAN UP: No state changes; fixture handles queue drain.