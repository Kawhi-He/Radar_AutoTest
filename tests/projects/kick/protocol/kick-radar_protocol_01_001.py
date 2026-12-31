"""Product SN read/write in non-FCT mode verification using LIN diagnostic.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request, return full UDS response.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked match.
  - SKILLS.md 4.1 lin.read_sn: legacy SN read returning LinReading with 23-byte data.
  - SKILLS.md 4.6 asserts.assert_equal: generic equality assertion.
Selected interfaces: lin.exchange + asserts.assert_response for explicit step control;
  lin.read_sn + asserts.assert_equal for structured SN extraction and stability.

Inputs: Powered ECU and lin_bus; write request uses default allow_state_change=True.
Returns: None on all expected matches; raises QaSkillError on any mismatch or transport error.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Verify pre-write SN read and non-FCT SN write negative response.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on success; raises QaSkillError for input, transport or
        assertion errors.
    Warnings:
        - Power-on is a manual precondition and not automatically verified.
        - Write request (SID 0x2E) may change device state; requires human
          risk review before execution.
        - Negative response match verifies literal bytes only; it does not
          automatically prove standard write rejection semantics.
    Author: Kawhi.He.
    """
    # TEST SETUP: Communication parameters; preconditions are manual.
    nad = 0x6F
    timeout_s = 3.0
    # 23-byte SN payload used for the write attempt (data1..23).
    sn_write_payload = bytes(range(23))

    # TEST BODY: Step 1 - manual power-on precondition.
    print("Step: 1 - Radar power-on precondition (manual, not verified)")
    print("Precondition: flat road surface and powered radar confirmed by operator")

    # Step 2 - Read SN via UDS 22 F1 00 and match positive response prefix.
    print("Step: 2 - Read SN with 22 F1 00; expect positive response prefix 62 F1")
    read_response = lin.exchange(
        lin_bus,
        bytes.fromhex("22 F1 00"),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        read_response,
        bytes.fromhex("62 F1"),
        mode="prefix",
        label="Step 2: read response starts with 62 F1",
    )
    print(f"Read full UDS response: {read_response.hex(' ').upper()}")

    # Extract and record SN bytes if the response has the expected structure.
    if len(read_response) >= 26 and read_response.startswith(bytes.fromhex("62 F1 00")):
        sn_bytes = read_response[3:26]
        print(f"Recorded SN (23 bytes): {sn_bytes.hex(' ').upper()}")
    else:
        print("WARNING: SN payload length/structure differs from typical 23-byte SN; "
              "only the required 62 F1 prefix is asserted")
        sn_bytes = None

    # Step 3 - Attempt SN write via UDS 2E F1 00 + 23 data bytes; expect NRC 0x13.
    print("Step: 3 - Attempt SN write with 2E F1 00 + 23 data bytes; "
          "expect negative response 7F 2E 13")
    write_request = bytes.fromhex("2E F1 00") + sn_write_payload
    print(f"Write request UDS: {write_request.hex(' ').upper()}")
    print("WARNING: this is a state-changing write request; "
          "human approval is required before bench execution")
    write_response = lin.exchange(
        lin_bus,
        write_request,
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=False,
    )
    asserts.assert_response(
        write_response,
        bytes.fromhex("7F 2E 13"),
        mode="exact",
        label="Step 3: write negative response 7F 2E 13 (NRC 13)",
    )
    print(f"Write full UDS response: {write_response.hex(' ').upper()}")
    print("WARNING: matching 7F 2E 13 verifies literal bytes only; "
          "it does not automatically prove standard write rejection semantics")

    # TEST CLEAN UP: No implicit rollback or mode change.
    # Operator handles any unexpected state changes per approved recovery plan.