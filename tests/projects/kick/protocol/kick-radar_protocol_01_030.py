"""Projection lamp 100% brightness test via LIN frames.

Knowledge base check date: 2026-12-28.
Skill references:
  - SKILLS.md 4.10 lin.send_frame / lin.read_frame for ordinary LIN frames
  - SKILLS.md 4.8 asserts.assert_response masked mode for bit-level checks
  - SKILLS.md 2.1 lin_bus fixture; no direct device access
Scope: Send frame ID 0x13 with enhanced checksum, read frame ID 0x14,
verify payload byte 0 bit4 is 0 using masked match via asserts.assert_response.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test_projection_lamp_100_percent_brightness(lin_bus):
    """Send the approved 100% brightness command and verify the response bit.

    Args:
        lin_bus: Framework-owned LIN session; do not open/close here.
    Returns:
        None on matching response; raises QaSkillError on any failure.
        Bit match only verifies the specified byte condition, not actual
        luminous intensity or current level.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed.
    send_frame_id = 0x13
    recv_frame_id = 0x14
    send_payload = bytes.fromhex("20 00 00 00 64 00 11")
    read_timeout_s = 1.0
    # Expected: byte 0 bit4 == 0; mask 0x10 isolates bit4.
    # Build 8-byte expected/mask to match full response length for masked mode.
    expected_payload = bytes([0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])
    mask_payload = bytes([0x10, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00])

    # TEST BODY: Step 1 is a manual precondition, not an automated action.
    print("Step: 1 - Radar powered and awakened (manual precondition)")
    print("Power-on and wake-up status are not automatically verified")

    print("Step: 2 - Send LIN frame ID 0x13 with enhanced checksum")
    response = lin.exchange_frame(
        lin_bus, send_frame_id, send_payload, recv_frame_id,
        timeout_s=read_timeout_s, enhanced_checksum=True,
    )
    print(f"Sent payload HEX: {send_payload.hex(' ').upper()}")

    print("Step: 3 - Read response frame ID 0x14 and verify byte 0 bit4 = 0")
    print(f"Received payload HEX: {response.hex(' ').upper()}")

    # Validate payload using asserts.assert_response in masked mode.
    asserts.assert_response(
        response,
        expected_payload,
        mode="masked",
        mask=mask_payload,
        label="Response byte 0 bit4 equals 0 (masked 0x10)",
    )

    # TEST CLEAN UP: No state rollback; fixture drains the LIN queue.
    print("WARNING: This test only checks the specified LIN response bit; "
          "it does not prove actual projection lamp brightness, current, "
          "or gradual brightening behavior.")