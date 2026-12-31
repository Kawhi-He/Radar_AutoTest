"""Product supply voltage reading via LIN diagnostic DID 0xF004.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix byte matching.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed session, no raw frame.
Selected interface: lin.exchange with prefix assertion for 62 F0 04 plus
length check for 4-byte positive response (SID+DID+1 byte DATA1).

Inputs: Powered and awakened radar on LIN; operator confirms preconditions.
Returns: None on matching response; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Read supply voltage DID 0xF004 and verify the positive response shape.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success. Raises QaSkillError for transport or assertion errors.
        The DATA1 byte value is not validated against an approved threshold.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are manual; no automatic power or wake-up.
    nad = 0x6F
    timeout_s = 3.0
    request = bytes.fromhex("22 F0 04")
    expected_prefix = bytes.fromhex("62 F0 04")
    expected_response_length = 4  # 62 F0 04 DATA1 -> 4 bytes total UDS

    print("Step: 1 - Preconditions (manual): radar powered and awakened")
    print("Precondition 'flat road surface' is a test scene requirement, "
          "not automatically verified by this script")
    print("No automatic power-on or wake-up command is sent by this case")

    # TEST BODY: Send UDS read by identifier 0xF004 and match prefix + length.
    print("Step: 2 - Send 22 F0 04 to read supply voltage")
    response = lin.exchange(
        lin_bus, request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        expected_prefix,
        mode="prefix",
        length=expected_response_length,
        label="Step 2: positive response starts with 62 F0 04 and total 4 bytes",
    )
    data1 = response[3]
    print(f"Supply voltage DATA1 byte: 0x{data1:02X} ({data1})")
    print("WARNING: DATA1 value semantics and scaling are not defined here; "
          "only the response format is checked")

    # TEST CLEAN UP: No state changes; fixture drains the LIN queue.
    # No mode switching, no write, no power control is performed by this case.