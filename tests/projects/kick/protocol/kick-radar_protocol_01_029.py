"""Projection lamp 70% brightness test via ordinary LIN frames.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.10 lin.send_frame / lin.read_frame for ordinary LIN frames
  - SKILLS.md 4.8 asserts.assert_response masked mode for bit-level checks
  - SKILLS.md 2.1 lin_bus fixture; no direct device access
Scope:
  - Send frame ID 0x13 with enhanced checksum and 8-byte payload.
  - Read frame ID 0x14 and verify bit 4 of the first payload byte is 0.
  - Brightness/current is manual observation only; no automatic judgment.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send the 70% brightness command and verify the response frame bit.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success; raises QaSkillError on transport or assertion failure.
        Bit-level match only proves the byte condition, not brightness/current.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are confirmed externally by the operator.
    send_frame_id = 0x13
    recv_frame_id = 0x14
    # Payload: 20 00 00 00 00 0A 00 11 (8 bytes)
    send_payload = bytes.fromhex("20 00 00 00 00 0A 00 11")
    enhanced_checksum = True
    read_timeout_s = 1.0

    # Expected: first byte bit4 = 0, other bits ignored for this check.
    # Mask 0x10 isolates bit4 (bit numbering from 0, LSB).
    expected_first_byte = 0x00
    mask_first_byte = 0x10

    # TEST BODY
    print("Step: 1 - Precondition: radar powered and awakened (manual)")
    print("Power-on and wake-up are external preconditions, not verified here")

    print(
        f"Step: 2 - Send LIN frame ID 0x{send_frame_id:02X} "
        f"with enhanced checksum"
    )
    print(f"Send payload HEX: {send_payload.hex(' ').upper()}")
    response = lin.exchange_frame(
        lin_bus, send_frame_id, send_payload, recv_frame_id,
        timeout_s=read_timeout_s, enhanced_checksum=enhanced_checksum,
    )

    print(f"Step: 3 - Read response frame ID 0x{recv_frame_id:02X}")
    print(f"Received payload HEX: {response.hex(' ').upper()}")

    print("Step: 4 - Verify bit4 of the first payload byte is 0")
    if len(response) < 1:
        raise asserts.QaSkillError(
            "UTA0504/LIN",
            "validate_response_length",
            "response payload is empty; cannot check first byte bit4",
        )
    # Build expected and mask buffers of length 1 for masked comparison.
    expected = bytes([expected_first_byte])
    mask = bytes([mask_first_byte])
    asserts.assert_response(
        response[:1],
        expected,
        mode="masked",
        mask=mask,
        length=1,
        label="First byte bit4 = 0 (bit numbering from 0, LSB)",
    )

    print("WARNING: brightness level and current must be observed manually; "
          "this script only verifies the LIN response byte condition")

    # TEST CLEAN UP: No state rollback or automatic power control.
    # The fixture drains the LIN queue; operator handles bench teardown.