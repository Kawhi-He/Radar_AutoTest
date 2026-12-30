"""Product SN read/write negative response verification using LIN diagnostic.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.9 run_steps: data-driven step executor with preflight and per-step budget.
Scope:
  - Send 22 F1 01 read and match the exact negative response 7F 22 31.
  - Send 2E F1 00 + 23 arbitrary bytes and match the exact negative response 7F 2E 13.
  - No power control, no mode switching, no SN restoration.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute read and write negative checks using approved UDS requests.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on matching responses; raises QaSkillError on any failure.
        Negative matches verify literal bytes, not business rejection semantics.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed; no power control.
    nad = 0x6F
    timeout_s = 3.0
    write_payload = bytes(range(23))  # data1..23: 00..16 hex, arbitrary per request.

    print("Step: 1 - Radar power-on is a manual precondition, not automated")
    print("Precondition 'flat road' is a vehicle-level scenario note, not verified here")

    # TEST BODY: Step 2 - read DID F101; expect exact negative response 7F 22 31.
    print("Step: 2 - Read DID F101; expect exact negative response 7F 22 31")
    read_response = lin.exchange(
        lin_bus,
        bytes.fromhex("22 F1 01"),
        nad=nad,
        timeout_s=timeout_s,
    )
    asserts.assert_response(
        read_response,
        bytes.fromhex("7F 22 31"),
        mode="exact",
        label="Step 2: read F101 exact negative 7F 22 31",
    )
    print(f"Read response HEX: {read_response.hex(' ').upper()}")

    # TEST BODY: Step 3 - write DID F100 with 23 arbitrary bytes; expect 7F 2E 13.
    print("Step: 3 - Write DID F100 with 23 arbitrary bytes; expect exact negative 7F 2E 13")
    print(f"Write data HEX: {write_payload.hex(' ').upper()}")
    print("WARNING: this is a write request; state may change even if a negative "
          "response is received. Operator-approved disposable ECU is assumed.")
    write_response = lin.exchange(
        lin_bus,
        bytes.fromhex("2E F1 00") + write_payload,
        nad=nad,
        timeout_s=timeout_s,
    )
    asserts.assert_response(
        write_response,
        bytes.fromhex("7F 2E 13"),
        mode="exact",
        label="Step 3: write F100 exact negative 7F 2E 13",
    )
    print(f"Write response HEX: {write_response.hex(' ').upper()}")

    # TEST CLEAN UP: No automatic rollback or SN restoration per approved scope.
    # Operator handles any unexpected state changes per external recovery plan.