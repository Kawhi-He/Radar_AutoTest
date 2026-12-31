"""Product ID (DID 0xF17C) read and write verification via LIN diagnostic.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix byte matching.
  - SKILLS.md 4.9 run_steps: data-driven step execution (not used here;
    explicit code chosen for clarity around the 23-byte payload and warnings).
Scope: Read DID 0xF17C, then write 23 arbitrary bytes to the same DID and
verify the exact positive response 6E F1 7C.

Inputs: Powered ECU and lin_bus; write request is enabled by default.
Returns: None on matching responses; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute read-then-write flow for product ID DID 0xF17C.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success. Raises QaSkillError for transport or assertion
        failures. Write success is asserted only by the exact 6E F1 7C
        response bytes specified by the user.
    Author: Kawhi.He.
    """
    # TEST SETUP: Operator powers the ECU manually; no automatic power control.
    nad = 0x6F
    timeout_s = 3.0
    did = 0xF17C
    # 23 arbitrary bytes for the write payload (data1..data23).
    write_data = bytes(range(23))
    expected_read_prefix = bytes.fromhex("62 F1 7C")
    expected_write_response = bytes.fromhex("6E F1 7C")

    # Precondition: external manual power-on; not verified by this script.
    print("Step: 1 - ECU powered on manually by operator")
    print("Power-on health is a manual precondition, not verified here")

    # TEST BODY: Step 2 - Read DID 0xF17C before write.
    print("Step: 2 - Read product ID DID 0xF17C before write")
    read_request = bytes([0x22, (did >> 8) & 0xFF, did & 0xFF])
    read_response = lin.exchange(
        lin_bus, read_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        read_response, expected_read_prefix, mode="prefix",
        label="Step 2: read response starts with 62 F1 7C",
    )
    print(f"Read response HEX: {read_response.hex(' ').upper()}")
    if len(read_response) >= 6:
        print(f"Product ID data HEX: {read_response[3:].hex(' ').upper()}")

    # Step 3 - Write 23 bytes to DID 0xF17C and verify exact positive response.
    print("Step: 3 - Write 23-byte product ID to DID 0xF17C")
    print(f"Write data HEX: {write_data.hex(' ').upper()}")
    print("WARNING: this is a state-changing write request; "
          "operator has approved the test and recovery plan")
    write_request = (
        bytes([0x2E, (did >> 8) & 0xFF, did & 0xFF]) + write_data
    )
    write_response = lin.exchange(
        lin_bus, write_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        write_response, expected_write_response, mode="exact",
        label="Step 3: write response exactly matches 6E F1 7C",
    )
    print(f"Write response HEX: {write_response.hex(' ').upper()}")

    # TEST CLEAN UP: No automatic rollback or mode changes.
    # Operator handles any unexpected state using an approved recovery plan.