"""Read hardware version via LIN diagnostic using 22 F1 93 request.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and get full UDS response.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.2 lin.read_hardware_version: legacy business API (not used here
    because it requires FCT mode entry, which is not approved per user answer).
  - TEST_LOGGING.md: use print('Step: ...') for approved steps; no manual log
    handler, no fake TX/RX lines.

Inputs: Powered ECU and lin_bus; request is SID 0x22 (read), no state change.
Returns: None on matching positive response prefix and 3-byte data length;
         raises QaSkillError on communication or assertion failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute hardware version read using UDS 22 F1 93 and verify response.

    Args:
        lin_bus: Framework-owned LIN session; do not open/close here.
    Returns:
        None on success; raises QaSkillError for transport or assertion errors.
    Author: Kawhi.He.
    """
    # TEST SETUP: Use default NAD and timeout per user confirmation.
    nad = 0x6F
    timeout_s = 3.0

    # TEST BODY
    print("Step: 1 - Radar power-on is a manual precondition, not verified here")
    print("Operator must confirm ECU is powered and LIN wiring is ready")

    print("Step: 2 - Send UDS 22 F1 93 to read hardware version")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex("22 F1 93"),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )

    print("Step: 3 - Verify positive response starts with 62 F1 93")
    asserts.assert_response(
        response,
        bytes.fromhex("62 F1 93"),
        mode="prefix",
        label="Hardware version response prefix 62 F1 93",
    )

    print("Step: 4 - Verify total response length equals 6 bytes (service + DID + 3 data bytes)")
    asserts.assert_response(
        response,
        bytes.fromhex("62 F1 93 00 00 00"),
        mode="masked",
        mask=bytes.fromhex("FF FF FF 00 00 00"),
        length=6,
        label="Hardware version response is exactly 6 bytes with 3 data bytes",
    )

    print(f"Hardware version data HEX: {response[3:].hex(' ').upper()}")

    # TEST CLEAN UP: No mode changes, no power control.
    # Fixture handles LIN receive queue cleanup.