"""Projection lamp 100% brightness test via LIN frames.

Knowledge base date: 2026-12-21.
Skill references:
  - SKILLS.md 4.10 lin.send_frame / lin.read_frame for ordinary LIN frames
  - SKILLS.md 4.8 asserts.assert_response masked mode for bit-level checks
  - SKILLS.md 2.1 lin_bus fixture; no direct device access
Scope: Send frame ID 0x13 with enhanced checksum, read frame ID 0x14,
verify bit 4 of the first payload byte is 0 using mask 0x10.
Brightness/current visual check is out of scope for this LIN script.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send the 100% brightness command and verify the response bit.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success; raises QaSkillError on transport or assertion failure.
        Bit check only validates the specified byte bit; it does not prove
        lamp brightness, current level or optical behavior.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are prepared externally by the operator.
    frame_id_tx = 0x13
    frame_id_rx = 0x14
    tx_payload = bytes.fromhex("20 00 00 00 64 00 11")
    read_timeout_s = 1.0

    # TEST BODY: Ordinary LIN frame flow, not UDS diagnostic.
    print("Step: 1 - Precondition: radar powered and awakened by operator")
    print("Power-on and wake-up are manual preconditions, not verified here")

    print("Step: 2 - Send brightness command on frame ID 0x13 (enhanced checksum)")
    response = lin.exchange_frame(
        lin_bus, frame_id_tx, tx_payload, frame_id_rx,
        timeout_s=read_timeout_s, enhanced_checksum=True,
    )

    print("Step: 3 - Read response frame ID 0x14 and check bit 4 = 0")

    # Expected first byte with bit 4 cleared; mask isolates bit 4 (0x10).
    expected_first_byte = b"\x00"
    mask_first_byte = b"\x10"
    asserts.assert_response(
        response[:1], expected_first_byte, mode="masked", mask=mask_first_byte,
        label="Response frame 0x14 first byte bit 4 is 0",
    )

    print(f"Response payload HEX: {response.hex(' ').upper()}")
    print("WARNING: This script validates only the specified LIN response bit.")
    print("Projection lamp gradual brightening, current and brightness levels")
    print("require external optical/current measurement and are not verified here.")

    # TEST CLEAN UP: No state change rollback; fixture drains the LIN queue.