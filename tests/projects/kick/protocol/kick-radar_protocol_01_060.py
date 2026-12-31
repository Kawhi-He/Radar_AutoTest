"""Projection lamp 60% brightness test via ordinary LIN frames.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.10 lin.send_frame / lin.read_frame for ordinary LIN frames
  - SKILLS.md 4.8 asserts.assert_response masked mode for bit-level checks
  - SKILLS.md 2.1 lin_bus fixture; no direct device access
Scope:
  - Send frame ID 0x13 with enhanced checksum and 8-byte payload.
  - Read frame ID 0x14 and verify bit 4 (bit0 = LSB) of the first byte is 0.
  - Brightness/current physical values are manually observed, not automated.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send 60% brightness command and verify the response bit condition.

    Args:
        lin_bus: Framework-owned LIN session; do not open/close here.
    Returns:
        None on successful frame exchange and bit match; raises QaSkillError
        on transport or assertion failures. Physical brightness/current
        must be confirmed manually by the operator.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed.
    frame_id_tx = 0x13
    frame_id_rx = 0x14
    payload_tx = bytes.fromhex("20 00 00 00 00 0A 00 11")
    timeout_s = 1.0

    # TEST BODY: Step 1 - external power-on / wake-up precondition.
    print("Step: 1 - Radar powered on and awakened (manual precondition)")
    print("Power-on and wake-up status are not automatically verified")

    # Step 2 - send ordinary LIN frame with enhanced checksum.
    print("Step: 2 - Send projection lamp 60% brightness command on frame 0x13")
    response = lin.exchange_frame(
        lin_bus, frame_id_tx, payload_tx, frame_id_rx,
        timeout_s=timeout_s, enhanced_checksum=True,
    )

    # Step 3 - read response frame and verify bit4 of byte 0 is 0.
    print("Step: 3 - Read response frame 0x14 and check bit4 of byte0 is 0")
    print("NOTE: bit numbering uses bit0 as the least significant bit")

    # Masked match on the first byte: ignore all bits except bit4 (0x10).
    expected_masked = b"\x00"
    mask = b"\x10"
    asserts.assert_response(
        response[:1], expected_masked, mode="masked", mask=mask,
        label="Step 3: response byte0 bit4 equals 0",
    )

    print(f"Response payload HEX: {response.hex(' ').upper()}")
    print("WARNING: projection lamp gradual brightening and current/brightness "
          "normalcy are manual observations; this script only verifies the "
          "received frame and the specified bit condition")

    # TEST CLEAN UP: No state rollback; fixture drains the LIN queue.
    # Operator restores bench state per the approved recovery plan.