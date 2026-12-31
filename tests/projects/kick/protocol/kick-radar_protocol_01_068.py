"""Product SN read/write via LIN diagnostic using EOL session.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked matching.
  - SKILLS.md 4.9 run_steps: data-driven step execution with preflight checks.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session.
Scope:
  - Enter EOL diagnostic session with the provided UDS request.
  - Read DID 0xF18C and verify the 20-byte SN value.
  - Write 20 arbitrary bytes to DID 0xF18C and verify positive response 6E F1 8C.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute EOL entry, SN read, and SN write with explicit assertions.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success; raises QaSkillError on transport or assertion failure.
        Write operation is a state change and requires manual risk review.
    Author: Kawhi.He.
    """
    # TEST SETUP: Operator powers the ECU and confirms bench readiness.
    nad = 0x6F
    timeout_s = 3.0
    eol_request = bytes.fromhex("10 64 52 24 64 59")
    read_did = bytes.fromhex("22 F1 8C")
    expected_read_prefix = bytes.fromhex("62 F1 8C")
    expected_sn = bytes.fromhex(
        "54 39 42 31 33 33 34 36 38 50 30 31 32 32 49 30 30 30 30 30"
    )
    # 20 arbitrary bytes for the write payload; values are not semantically validated.
    write_payload = bytes(range(20))
    write_request = bytes.fromhex("2E F1 8C") + write_payload
    expected_write_response = bytes.fromhex("6E F1 8C")

    # TEST BODY
    print("Step: 1 - Enter EOL diagnostic session")
    eol_response = lin.exchange(
        lin_bus, eol_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        eol_response, bytes.fromhex("50 64"), mode="prefix",
        label="Step 1: EOL session entry positive response prefix",
    )
    print(f"EOL entry response HEX: {eol_response.hex(' ').upper()}")

    print("Step: 2 - Read SN DID F18C and verify 20-byte value")
    read_response = lin.exchange(
        lin_bus, read_did, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        read_response, expected_read_prefix, mode="prefix",
        label="Step 2: read response starts with 62 F1 8C",
    )
    asserts.assert_response(
        read_response, expected_sn, mode="contains",
        label="Step 2: read response contains the 20-byte SN value",
    )
    print(f"Read response HEX: {read_response.hex(' ').upper()}")

    print("Step: 3 - Write 20-byte SN to DID F18C")
    print(f"Write payload HEX: {write_payload.hex(' ').upper()}")
    print("WARNING: write payload uses arbitrary bytes; "
          "this is a state-changing operation approved manually")
    write_response = lin.exchange(
        lin_bus, write_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        write_response, expected_write_response, mode="exact",
        label="Step 3: write response is exactly 6E F1 8C",
    )
    print(f"Write response HEX: {write_response.hex(' ').upper()}")

    # TEST CLEAN UP: No automatic mode exit or SN restore per requirements.
    # Operator handles post-test state according to the approved recovery plan.