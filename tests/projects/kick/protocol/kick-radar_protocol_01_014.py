"""Write distance index parameter and verify the requested negative response.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN diagnostic.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match for UDS payload.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed session; no direct device calls.
  - TEST_LOGGING.md: use print('Step: ...') for approved steps; no fake logs.

Inputs: Powered radar ECU on LIN with NAD=0x7F; write request is allowed by default.
Returns: None on exact negative response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send 2E 60 01 write request and verify the exact 7F 2E 31 negative response.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on matching response; raises QaSkillError for transport or assertion errors.
        Matching the negative bytes confirms only the literal payload, not the business reason.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are verified externally by the operator.
    nad = 0x7F
    timeout_s = 3.0
    request_hex = "2E 60 01"
    expected_hex = "7F 2E 31"

    print("Step: 1 - Radar powered on and LIN ready (manual precondition)")
    print("Power-on health and flat-road precondition are not verified automatically")

    # TEST BODY: Send the write request and match the exact negative UDS response.
    # LIN wire frames (3C/3D, NAD, PCI) are handled by lin.exchange; we pass only UDS bytes.
    print("Step: 2 - Send write distance index request (2E 60 01)")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
    )

    print("WARNING: matching the negative response bytes only confirms literal equality; "
          "it does not automatically prove the request was rejected for a specific business reason")
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: exact negative response 7F 2E 31",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No rollback or mode changes.
    # Operator handles any unexpected state changes using an approved recovery plan.