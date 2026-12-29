"""Read an arbitrary SN, then match the requested SN-write negative bytes.

Inputs: Powered ECU and lin_bus; read/write requests are enabled by default.
Returns: Pytest result for prefix 62 F1 and literal sequence 7F 22 only.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation=None):
    """Execute the user's three steps without an external case JSON.

    Args:
        lin_bus: Framework-owned LIN session, using the configured channel.
        lin_activation: Completed 10-second activation warm-up; remains active
            through the test.
    Returns:
        None on matching responses; raises QaSkillError on any failure.
        Matching 7F 22 is not proof that the 2E request was rejected.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.
    # TEST SETUP: The operator prepares the bench before running this case.
    nad = 0x6F
    timeout_s = 3.0
    sn_to_write = bytes(range(23))  # Custom data1..23: 00 through 16 hex.

    # TEST BODY: Step 1 is an external precondition, not an action.
    print("Step: 1 - ECU already powered; skip automatic power-on")
    print("Power-on health is a manual precondition, not verified here")

    # Wire request: 3C 6F 03 22 F1 00 FF FF FF.
    print("Step: 2 - Read SN; expect prefix 62 F1, SN content arbitrary")
    read_response = lin.exchange(
        lin_bus, bytes.fromhex("22 F1 00"), nad=nad, timeout_s=timeout_s,
    )
    asserts.assert_response(
        read_response, bytes.fromhex("62 F1"), mode="prefix",
        label="Step 2: read response starts with 62 F1",
    )
    print(f"Read response HEX: {read_response.hex(' ').upper()}")
    if read_response.startswith(bytes.fromhex("62 F1 00")):
        print(f"SN HEX: {read_response[3:].hex(' ').upper()}")
    else:
        print("SN not extracted: only the required 62 F1 prefix exists")

    # Wire FF: 3C 6F 10 1A 2E F1 00 00 01; CFs generated internally.
    print("Step: 3 - Attempt SN write; expect response containing 7F 22")
    print(f"Write SN data HEX: {sn_to_write.hex(' ').upper()}")
    print("WARNING: request SID is 2E, expected echoed SID is 22; "
          "checking literal bytes, not proving standard write rejection")
    write_response = lin.exchange(
        lin_bus, bytes.fromhex("2E F1 00") + sn_to_write,
        nad=nad, timeout_s=timeout_s,
    )
    asserts.assert_response(
        write_response, bytes.fromhex("7F 22"), mode="contains",
        label="Step 3: write response contains user-specified 7F 22",
    )

    # TEST CLEAN UP: No mode changes, automatic SN restoration or retries.
    # Operator handles unexpected writes using an approved recovery plan.
