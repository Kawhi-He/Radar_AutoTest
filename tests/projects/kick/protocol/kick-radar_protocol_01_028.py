"""Projection lamp 10% brightness test via ordinary LIN frames.

Knowledge base check date: 2026-12-28.
Skill references:
  - SKILLS.md 4.10 lin.send_frame / lin.read_frame for ordinary LIN frames
  - SKILLS.md 4.6 asserts.assert_equal for value comparison
  - SKILLS.md 2.1 lin_bus fixture lifecycle and queue cleanup
Scope: Send frame 0x13 with enhanced checksum, read frame 0x14,
verify bit 4 of the first payload byte is 0 using assert_equal.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send 10% brightness command and verify the response frame bit.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success; raises QaSkillError on transport or assertion failure.
        Bit match only verifies payload bytes, not physical brightness or current.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed.
    frame_id_tx = 0x13
    frame_id_rx = 0x14
    tx_payload = bytes.fromhex("20 00 00 00 00 00 00 11")
    timeout_s = 1.0
    bit_mask = 0x10
    expected_bit_value = 0x00

    # TEST BODY: Send command and read response using ordinary LIN frames.
    print("Step: 1 - Radar power-on and wake-up are manual preconditions")
    print("Power-on health is not verified automatically by this script")

    print("Step: 2 - Send projection lamp 10% brightness command on frame 0x13")
    response = lin.exchange_frame(
        lin_bus, frame_id_tx, tx_payload, frame_id_rx,
        timeout_s=timeout_s, enhanced_checksum=True,
    )

    print("Step: 3 - Read response frame 0x14 and check bit4 of byte0 is 0")
    actual_bit_value = response[0] & bit_mask
    asserts.assert_equal(
        actual_bit_value, expected_bit_value,
        label="Response frame 0x14 byte0 bit4 is 0",
    )
    print(f"Response payload HEX: {response.hex(' ').upper()}")
    print("WARNING: This bit check only validates LIN payload bytes; "
          "it does not prove lamp brightness gradient, current level, or "
          "physical light output is normal")

    # TEST CLEAN UP: No state rollback; fixture drains the LIN queue.
    # Operator handles any post-test lamp state per approved recovery plan.