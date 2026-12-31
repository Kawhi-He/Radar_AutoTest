"""Exit dark-box calibration mode and enter customer mode via UDS 10 01.

Knowledge base check date: 2026-12-28.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and receive full response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact byte match.
  - SKILLS.md 2.1 lin_bus fixture and lin_activation for Kick radar warm-up.
  - SKILLS.md 4.4 lin.enter_customer_mode is available but this script uses the
    explicit 10 01 exchange to match the user-specified wire bytes.
Selected interface: lin.exchange + asserts.assert_response (exact match).

Inputs: Powered radar on bench, LIN connected, lin_activation completed.
Returns: None on exact positive response match; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation):
    """Send UDS 10 01 and verify the exact positive response 50 01.

    Args:
        lin_bus: Framework-owned LIN session; do not create or close here.
        lin_activation: Kick radar 10-second warm-up and active scheduling.
    Returns:
        None on exact match of the expected positive response; raises
        QaSkillError on transport failure or response mismatch.
    Author: Kawhi.He.
    """
    # TEST SETUP: Use default NAD and timeout per public contract.
    nad = 0x6F
    timeout_s = 3.0
    request_hex = "10 01"
    expected_hex = "50 01"

    # TEST BODY:
    # Precondition: radar powered and LIN ready; activation fixture handles
    # the Kick LDF scheduling and warm-up, not power control.
    print("Step: 1 - Radar powered and LIN activation running (fixture)")
    print("Power-on state is a manual precondition, not verified automatically")

    # Wire request: 3C 6F 02 10 01 FF FF FF (SF, NAD=0x6F, UDS=10 01).
    print("Step: 2 - Send UDS 10 01 to enter customer mode")
    response = lin.exchange(
        lin_bus,
        bytes.fromhex(request_hex),
        nad=nad,
        timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response,
        bytes.fromhex(expected_hex),
        mode="exact",
        label="Step 2: exact positive response 50 01 for 10 01",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No additional rollback; entering customer mode is the
    # intended final state per the case goal. The fixture drains the queue.