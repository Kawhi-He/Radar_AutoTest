"""Product SN read/write in non-FCT mode (kick-radar_protocol_01_001).

Knowledge base check date: 2026-12-15.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and receive full UDS response.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains byte matching.
  - SKILLS.md 4.6 asserts.assert_equal: generic equality assertion.
  - SKILLS.md 2 fixtures: lin_bus is framework-managed; no direct device calls.
  - TEST_LOGGING.md 9: use print('Step: ...') for approved steps only.

Inputs: Powered ECU and lin_bus; read and write requests use API default allow_state_change=True.
Returns: None on matching responses; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute SN read and write attempt in non-FCT mode and verify responses.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on success; raises QaSkillError for transport or assertion errors.
        Negative response match only verifies literal bytes, not business rejection semantics.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed; no power control here.
    nad = 0x6F
    timeout_s = 3.0
    write_data = bytes(range(23))  # Arbitrary 23-byte test data: 00..16 hex.

    # TEST BODY
    print("Step: 1 - Radar powered on (precondition, not verified automatically)")
    print("Power-on status must be confirmed manually before execution")

    # Step 2: Read SN using UDS 22 F1 00; expect positive response prefix 62 F1.
    print("Step: 2 - Read SN via 22 F1 00; expect response starting with 62 F1")
    read_response = lin.exchange(
        lin_bus,
        bytes.fromhex("22 F1 00"),
        nad=nad,
        timeout_s=timeout_s,
    )
    asserts.assert_response(
        read_response,
        bytes.fromhex("62 F1"),
        mode="prefix",
        label="Step 2: read SN positive response prefix",
    )
    # Record SN bytes if response structure matches 62 F1 00 + 23 bytes data.
    if read_response.startswith(bytes.fromhex("62 F1 00")) and len(read_response) >= 26:
        sn_data = read_response[3:26]
        print(f"Recorded SN HEX: {sn_data.hex(' ').upper()}")
        asserts.assert_equal(len(sn_data), 23, label="Step 2: SN byte count")
    else:
        print("SN structure note: response matches 62 F1 prefix; full SN not extracted")

    # Step 3: Write SN attempt using UDS 2E F1 00 + 23 bytes; expect negative response 7F 2E 13.
    print("Step: 3 - Attempt SN write via 2E F1 00 + 23 bytes; expect 7F 2E 13")
    print(f"Write data HEX: {write_data.hex(' ').upper()}")
    print("WARNING: this is a write request; non-FCT negative response is expected. "
          "Match verifies literal bytes only, not standard rejection semantics.")
    write_request = bytes.fromhex("2E F1 00") + write_data
    write_response = lin.exchange(
        lin_bus,
        write_request,
        nad=nad,
        timeout_s=timeout_s,
    )
    asserts.assert_response(
        write_response,
        bytes.fromhex("7F 2E 13"),
        mode="exact",
        label="Step 3: write SN negative response 7F 2E 13",
    )

    # TEST CLEAN UP: No SN restoration or mode change per approved scope.
    # Operator handles any unexpected state using an external recovery plan.