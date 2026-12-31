"""Projection lamp off verification via ordinary LIN frames.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.10 lin.send_frame / lin.read_frame for ordinary LIN frames
  - SKILLS.md 4.8 asserts.assert_response masked mode for bit-level checks
  - SKILLS.md 2.1 lin_bus fixture; no direct device access
Profile: Ordinary LIN single-frame (not UDS diagnostic).
Inputs: lin_bus fixture; preconditions (power, wake-up, flat road) are manual.
Returns: None on matching response; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send frame 0x13 to turn off the projection lamp and verify frame 0x14 bit4=0.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success. Raises QaSkillError for transport or assertion failures.
        Bit match only verifies the specified payload bit, not optical brightness.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are manual; no automatic power or wake control.
    tx_frame_id = 0x13
    rx_frame_id = 0x14
    tx_payload = bytes.fromhex("00 00 00 00 00 00 00 11")
    timeout_s = 1.0

    # TEST BODY: Step 1 is an external manual precondition.
    print("Step: 1 - Radar power-on and wake-up (manual precondition)")
    print("Power-on health and flat road placement are not verified by this script")

    # Step 2: Send the ordinary LIN frame with enhanced checksum.
    print("Step: 2 - Send LIN frame ID 0x13 to turn off the projection lamp")
    response = lin.exchange_frame(
        lin_bus, tx_frame_id, tx_payload, rx_frame_id,
        timeout_s=timeout_s, enhanced_checksum=True,
    )

    # Step 3: Receive the response frame and verify bit 4 of the first byte is 0.
    print("Step: 3 - Read LIN frame ID 0x14 and verify byte 0 bit4 = 0")

    # Expected first byte: bit4 = 0, other bits ignored; mask 0x10 selects bit4.
    expected_first_byte = b"\x00"
    mask_first_byte = b"\x10"
    asserts.assert_response(
        response[:1], expected_first_byte, mode="masked", mask=mask_first_byte,
        label="Step 3: frame 0x14 byte 0 bit4 is 0",
    )
    print(f"Received frame 0x14 payload HEX: {response.hex(' ').upper()}")
    print("WARNING: bit-level match only confirms the specified payload bit; "
          "it does not prove the projection lamp has actually dimmed off optically")

    # TEST CLEAN UP: No state rollback or retries.
    # The fixture drains the LIN queue; no mode or power changes are performed.