"""Product SN read/write in FCT mode using custom UDS requests.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN diagnostic.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.6 asserts.assert_equal: generic equality assertion.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed session, no direct device access.
Scope:
  - Uses custom FCT enter UDS (10 62 52 24 64 59) and matches prefix 50 62 per user answer.
  - Reads SN via 22 F1 00 and verifies prefix 62 F1.
  - Writes a random 23-byte SN via 2E F1 00 and verifies exact positive response 6E F1 00.
  - Writes the approved default SN value and verifies exact positive response 6E F1 00.
  - Restores default SN in cleanup finally block.
Author: Kawhi.He.
"""

import os
import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute SN read/write flow in FCT mode with random and default values.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on all matching responses; raises QaSkillError on any failure.
    Author: Kawhi.He.
    """
    # TEST SETUP: Validate constants and preconditions; never switch power.
    nad = 0x6F
    timeout_s = 3.0
    fct_request = bytes.fromhex("10 62 52 24 64 59")
    fct_expected_prefix = bytes.fromhex("50 62")
    sn_read_request = bytes.fromhex("22 F1 00")
    sn_read_expected_prefix = bytes.fromhex("62 F1")
    sn_write_positive_response = bytes.fromhex("6E F1 00")
    default_sn = bytes.fromhex(
        "0B 0C 0D 4D 66 8F A3 B1 C2 D4 E5 F7 18 29 3A 4B 5C 6D 7E 80 91 A2 B3"
    )
    if len(default_sn) != 23:
        raise ValueError("default SN must be exactly 23 bytes")

    # Generate random 23-byte SN for step 4.
    random_sn = os.urandom(23)

    # Preconditions: power-on is manual; Skill does not control power.
    print("Step: 1 - Radar power-on is a manual precondition, not automated")
    print("Power-on health is verified externally by the operator")

    fct_entered = False
    try:
        # TEST BODY: Step 2 - Enter FCT mode with custom UDS.
        print("Step: 2 - Enter FCT mode using custom 10 62 52 24 64 59 request")
        fct_resp = lin.exchange(
            lin_bus, fct_request, nad=nad, timeout_s=timeout_s,
            wait_for_final_response=True,
        )
        asserts.assert_response(
            fct_resp, fct_expected_prefix, mode="prefix",
            label="Step 2: FCT enter response starts with 50 62",
        )
        fct_entered = True
        print(f"FCT enter response HEX: {fct_resp.hex(' ').upper()}")

        # Step 3 - Read SN before write; expect prefix 62 F1.
        print("Step: 3 - Read SN before write; expect prefix 62 F1")
        read_before_resp = lin.exchange(
            lin_bus, sn_read_request, nad=nad, timeout_s=timeout_s,
            wait_for_final_response=True,
        )
        asserts.assert_response(
            read_before_resp, sn_read_expected_prefix, mode="prefix",
            label="Step 3: pre-write SN read response starts with 62 F1",
        )
        print(f"Pre-write SN response HEX: {read_before_resp.hex(' ').upper()}")

        # Step 4 - Write random 23-byte SN; expect exact 6E F1 00.
        print("Step: 4 - Write random 23-byte SN; expect 6E F1 00 positive response")
        print(f"Random SN data HEX: {random_sn.hex(' ').upper()}")
        write_random_resp = lin.exchange(
            lin_bus, bytes.fromhex("2E F1 00") + random_sn,
            nad=nad, timeout_s=timeout_s,
            wait_for_final_response=True,
        )
        asserts.assert_response(
            write_random_resp, sn_write_positive_response, mode="exact",
            label="Step 4: random SN write exact positive response 6E F1 00",
        )
        print(f"Random write response HEX: {write_random_resp.hex(' ').upper()}")

        # Step 5 - Write approved default SN; expect exact 6E F1 00.
        print("Step: 5 - Write approved default SN; expect 6E F1 00 positive response")
        print(f"Default SN data HEX: {default_sn.hex(' ').upper()}")
        write_default_resp = lin.exchange(
            lin_bus, bytes.fromhex("2E F1 00") + default_sn,
            nad=nad, timeout_s=timeout_s,
            wait_for_final_response=True,
        )
        asserts.assert_response(
            write_default_resp, sn_write_positive_response, mode="exact",
            label="Step 5: default SN write exact positive response 6E F1 00",
        )
        print(f"Default write response HEX: {write_default_resp.hex(' ').upper()}")

    finally:
        # TEST CLEAN UP: Restore default SN if FCT was entered and a write may have happened.
        # This is an approved recovery plan; failure still propagates.
        if fct_entered:
            print("Cleanup: Restore approved default SN value")
            try:
                restore_resp = lin.exchange(
                    lin_bus, bytes.fromhex("2E F1 00") + default_sn,
                    nad=nad, timeout_s=timeout_s,
                    wait_for_final_response=True,
                )
                asserts.assert_response(
                    restore_resp, sn_write_positive_response, mode="exact",
                    label="Cleanup: restore default SN exact positive response 6E F1 00",
                )
                print("Cleanup: default SN restored successfully")
            except Exception as exc:
                print(f"WARNING: cleanup restore SN failed: {exc}")
                raise
        else:
            print("Cleanup: FCT was not entered; no SN restore attempted")