"""Radar projection lamp calibration negative response test via LIN diagnostic.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request over LIN diagnostic, return full UDS bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match for UDS response.
  - SKILLS.md 3.4: exchange returns first complete UDS response including negative response as-is.
  - SKILLS.md 2.1: lin_bus fixture manages session; do not open/close here.
Selected interface: lin.exchange + asserts.assert_response (exact mode).

Inputs: Powered radar ECU on LIN bus; NAD=0x7F (127); 31 01 F0 00 routine control request.
Returns: None on exact negative response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute the radar projection lamp calibration negative response check.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on matching the exact negative response bytes.
        Matching only proves byte equality, not the business reason for rejection.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are verified manually by the operator.
    nad = 0x7F
    timeout_s = 3.0
    request_hex = "31 01 F0 00"
    expected_hex = "7F 31 31"

    print("Step: 1 - Radar powered on and placed on flat road (manual precondition)")
    print("Power state and flat road placement are not verified automatically")

    # TEST BODY: Send UDS routine control request and match exact negative response.
    # Wire frame: 3C 7F 04 31 01 F0 00 (SF; payload length=4).
    print("Step: 2 - Send routine control 31 01 F0 00 and expect exact 7F 31 31")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
    )
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: exact negative response 7F 31 31",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")
    print("WARNING: byte match only; no automatic interpretation of NRC 0x31")

    # TEST CLEAN UP: No state rollback or power control.
    # Operator handles any side effects of the routine control attempt
    # according to an approved recovery plan.