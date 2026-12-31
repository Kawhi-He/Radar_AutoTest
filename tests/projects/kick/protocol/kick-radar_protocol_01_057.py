"""EOL calibration mode entry verification via LIN diagnostic.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request over LIN diagnostic, auto SF/MF framing.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match for UDS response.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed session, no direct device access.
  - TEST_LOGGING.md: use print('Step: ...') for approved steps; no fake log entries.

Inputs: Powered radar and lin_bus fixture; 10 64 request is a state-changing mode entry.
Returns: None on exact positive response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Enter EOL calibration mode and verify the exact positive response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on matching 50 64 response; raises QaSkillError on transport or
        assertion failure. Mode change requires pre-run human risk review.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are prepared externally; no power control here.
    nad = 0x6F
    timeout_s = 3.0
    # UDS request: 10 64 52 24 64 59 (6 bytes => single SF on wire).
    # Original LIN frame shown in spec: 3C 7F 06 10 64 52 24 64 59.
    request_hex = "10 64 52 24 64 59"
    # UDS expected positive response: 50 64.
    # Original LIN frame shown in spec: 3D 7F 02 50 64.
    expected_hex = "50 64"

    # TEST BODY
    print("Step: 1 - Radar powered and awakened manually; no automatic power control")
    print("Power-on and wake-up health are manual preconditions, not verified here")

    print("Step: 2 - Send EOL calibration mode entry request (10 64 ...)")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    print(f"Request UDS HEX: {request_hex}")
    print(f"Response UDS HEX: {response.hex(' ').upper()}")
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: EOL calibration mode positive response 50 64",
    )

    # TEST CLEAN UP: No automatic mode exit per approved requirement.
    # Operator handles post-test state per the reviewed recovery plan.