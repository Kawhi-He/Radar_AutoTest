"""Internal software version number read test via LIN diagnostic.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.3 lin.read_software_version (legacy 003 path, 64-byte data)
  - SKILLS.md 4.7 lin.exchange (generic UDS exchange, returns full UDS bytes)
  - SKILLS.md 4.8 asserts.assert_response (exact/prefix/contains/masked matching)
  - SKILLS.md 4.6 asserts.assert_equal (generic equality assertion)
Selected interface: lin.exchange + asserts.assert_response + asserts.assert_equal.
Scope: Send 22 F1 95 read software version request and verify exact 67-byte positive
response with the approved 64-byte data payload.

Inputs: Powered ECU and lin_bus fixture; radar is in default customer mode.
Returns: None on exact response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Read internal software version and verify the exact approved response.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on success; raises QaSkillError for transport or assertion errors.
    Author: Kawhi.He.
    """
    # TEST SETUP: Validate static parameters; power-on is a manual precondition.
    nad = 0x6F
    timeout_s = 3.0
    request = bytes.fromhex("22 F1 95")
    expected_payload = bytes.fromhex(
        "62 F1 95"
        "41 4D 31 30 30 41 41 5F 46 5F 31 2E 32 30 5F 31"
        "2E 30 31 37 2E 30 31 30 5F 46 52 5F 56 30 31 00"
        "01 48 00 78 70 47 00 00 A4 00 00 20 10 B5 0A 48"
        "00 78 01 28 01 D1 03 F0 83 FB 08 48 00 78 01 28"
    )
    expected_length = 67  # 62 F1 95 + 64 data bytes.

    # TEST BODY: Step 1 is an external manual precondition.
    print("Step: 1 - Radar powered on manually; automatic power control is not supported")
    print("Power-on health is a manual precondition, not verified here")

    print("Step: 2 - Send 22 F1 95 to read software version")
    response = lin.exchange(
        lin_bus, request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    print("Step: 3 - Verify exact 67-byte positive response with approved data")
    asserts.assert_equal(
        len(response), expected_length,
        label="Software version UDS response byte count",
    )
    asserts.assert_response(
        response, expected_payload, mode="exact",
        label="Step 3: exact software version response match",
    )

    # TEST CLEAN UP: No state changes; fixture handles queue drain.
    # No mode switch or power control is performed by this script.