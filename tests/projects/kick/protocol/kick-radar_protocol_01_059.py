"""Projection lamp 10% brightness test via ordinary LIN frames.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.10 lin.send_frame / lin.read_frame for ordinary LIN frames
  - SKILLS.md 4.8 asserts.assert_response masked mode for bit-level checks
  - TEST_LOGGING.md: print Step: lines before approved actions

Scope: Send frame ID 0x13 with enhanced checksum, read frame ID 0x14,
and verify bit 4 of the first payload byte is 0 using mask 0x10.
Brightness/current behavior is not automatically measured per user answer.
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
        Bit check only validates the payload byte, not lamp brightness or current.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are prepared manually by the operator.
    frame_id_tx = 0x13
    frame_id_rx = 0x14
    tx_payload = bytes.fromhex("20 00 00 00 00 00 00 11")
    read_timeout_s = 1.0

    print("Step: 1 - Radar power-on and wake-up completed manually")
    print("Power-on and wake-up health are manual preconditions, not verified here")

    # TEST BODY: Send ordinary LIN frame and read response frame.
    print("Step: 2 - Send frame ID 0x13 with enhanced checksum")
    response = lin.exchange_frame(
        lin_bus, frame_id_tx, tx_payload, frame_id_rx,
        timeout_s=read_timeout_s, enhanced_checksum=True,
    )

    print("Step: 3 - Read response frame ID 0x14 and check bit 4 of byte 0 is 0")

    # Expected byte 0 bit 4 = 0; mask 0x10 isolates bit 4 (bit numbering from 0).
    expected = b"\x00"
    mask = b"\x10"
    asserts.assert_response(
        response[:1],
        expected,
        mode="masked",
        mask=mask,
        label="Step 3: response byte 0 bit 4 equals 0",
    )

    print(f"Response payload HEX: {response.hex(' ').upper()}")
    print("WARNING: This check validates only the specified bit in the LIN "
          "frame payload. It does not prove projection lamp brightness, "
          "current level, or gradual brightening behavior, which require "
          "manual or additional instrument verification.")

    # TEST CLEAN UP: No state rollback is performed by this script.
    # The fixture drains the LIN receive queue after the test.