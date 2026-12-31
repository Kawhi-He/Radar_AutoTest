"""Radar projection lamp calibration via UDS diagnostic requests.

Knowledge base date: 2026-12-28.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and get full response bytes
  - SKILLS.md 4.8 asserts.assert_response: exact byte match
  - SKILLS.md 2.1 lin_activation fixture: Kick LDF FM_Normal_LHZCU_LIN8 warm-up
  - TEST_LOGGING.md: use print('Step: ...') for approved steps
Inputs: Powered radar with LIN connection and lin_activation fixture.
Returns: None on successful positive responses; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import time

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation):
    """Execute the approved projection lamp calibration UDS steps.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
        lin_activation: Completed 10-second radar warm-up; remains active
            through the test.
    Returns:
        None on matching positive responses; raises QaSkillError for
        transport or assertion errors.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.

    post_activation_wait_s = 5.0
    print(f"Post-activation wait: {post_activation_wait_s:.1f}s")
    time.sleep(post_activation_wait_s)

    # TEST SETUP: Communication parameters and preconditions.
    nad = 0x6F
    default_timeout_s = 3.0
    calibration_timeout_s = 5.0  # Shared by the start request and all response polls.
    inter_step_wait_s = 10.0
    calibration_request = bytes.fromhex("31 01 F0 00")

    print("Step: 1 - Preconditions verified manually (flat road, corner reflector)")
    print("Power-on state and 12V supply are manual preconditions, not verified here")

    # TEST BODY: Step 2 - Enter dark-box mode (10 64).
    print("Step: 2 - Request dark-box mode with SID 10 64")
    session_response = lin.exchange(
        lin_bus,
        bytes.fromhex("10 64 52 24 64 59"),
        nad=nad,
        timeout_s=default_timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        session_response,
        bytes.fromhex("50 64"),
        mode="exact",
        label="Step 2: positive response for 10 64 session control",
    )
    print(f"Session response HEX: {session_response.hex(' ').upper()}")

    print(f"Waiting {inter_step_wait_s:.1f}s after session control before calibration")
    time.sleep(inter_step_wait_s)

    # TEST BODY: Step 3 - Routine control start calibration (31 01 F0 00).
    print("Step: 3 - Start projection lamp calibration routine 31 01 F0 00")
    print("WARNING: calibration is a state-changing routine; approved recovery plan required")
    # After 7F 31 78, keep polling 0x3D without resending the start request.
    # The final response can arrive about 100 ms after the pending response.
    calibration_response = lin.exchange(
        lin_bus,
        calibration_request,
        nad=nad,
        timeout_s=calibration_timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        calibration_response,
        bytes.fromhex("71 01 F0 00 01"),
        mode="exact",
        label="Step 3: positive response for 31 01 F0 00 routine start",
    )
    print(f"Final calibration response HEX: {calibration_response.hex(' ').upper()}")

    # TEST CLEAN UP: No automatic rollback or mode restoration.
    # Operator handles post-calibration state per the approved recovery plan.
