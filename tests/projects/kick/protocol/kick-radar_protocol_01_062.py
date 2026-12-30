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

    # TEST SETUP: Communication parameters and preconditions.
    nad = 0x6F
    default_timeout_s = 3.0
    calibration_timeout_s = 5.0  # Calibration takes ~3s; add budget margin.
    calibration_poll_interval_s = 1.0  # Interval between NRC 78 reads: 1s per instruction.
    calibration_max_polls = 3  # Total additional reads after initial NRC 78: 3 times.
    inter_step_wait_s = 10.0  # Wait between step 2 and step 3.
    nrc_78 = bytes.fromhex("7F 31 78")
    calibration_request = bytes.fromhex("31 01 F0 00")
    diagnostic_frame_id = 0x3D  # Standard LIN diagnostic response frame ID (6-bit, no parity)

    print("Step: 1 - Preconditions verified manually (flat road, corner reflector)")
    print("Power-on state and 12V supply are manual preconditions, not verified here")

    # TEST BODY: Step 2 - Enter extended diagnostic session (10 64).
    print("Step: 2 - Request extended diagnostic session with SID 10 64")
    session_response = lin.exchange(
        lin_bus,
        bytes.fromhex("10 64 52 24 64 59"),
        nad=nad,
        timeout_s=default_timeout_s,
    )
    asserts.assert_response(
        session_response,
        bytes.fromhex("50 64"),
        mode="exact",
        label="Step 2: positive response for 10 64 session control",
    )
    print(f"Session response HEX: {session_response.hex(' ').upper()}")

    # Wait 2s after step 2 before executing step 3.
    print(f"Waiting {inter_step_wait_s:.1f}s after session control before calibration")
    time.sleep(inter_step_wait_s)

    # TEST BODY: Step 3 - Routine control start calibration (31 01 F0 00).
    print("Step: 3 - Start projection lamp calibration routine 31 01 F0 00")
    print("WARNING: calibration is a state-changing routine; approved recovery plan required")
    calibration_response = lin.exchange(
        lin_bus,
        calibration_request,
        nad=nad,
        timeout_s=calibration_timeout_s,
    )
    print(f"Initial calibration response HEX: {calibration_response.hex(' ').upper()}")

    # Handle NRC 78: do NOT resend the start request; only read pending response via diagnostic frame.
    # Poll up to calibration_max_polls times, 1s apart.
    poll_count = 0
    while calibration_response == nrc_78 and poll_count < calibration_max_polls:
        poll_count += 1
        print(f"NRC 78 received; read attempt {poll_count}/{calibration_max_polls} "
              f"after {calibration_poll_interval_s:.1f}s wait (start request NOT resent)")
        time.sleep(calibration_poll_interval_s)
        # Read pending response directly from diagnostic response frame 0x3D without resending request.
        raw_frame = lin.read_frame(
            lin_bus,
            diagnostic_frame_id,
            timeout_s=calibration_timeout_s,
        )
        # Extract UDS response payload from LIN diagnostic frame (skip NAD and PCI bytes for single-frame)
        # For single-frame responses: frame[0] = NAD, frame[1] = PCI (length + type), frame[2:] = UDS data
        if len(raw_frame) >= 2 and (raw_frame[1] >> 4) == 0:  # Single frame
            response_length = raw_frame[1] & 0x0F
            calibration_response = raw_frame[2:2 + response_length]
        else:
            # Fallback: treat full payload as response if format unexpected
            calibration_response = raw_frame
        print(f"Read {poll_count} calibration response HEX: {calibration_response.hex(' ').upper()}")

    if calibration_response == nrc_78:
        print("WARNING: calibration still returning NRC 78 after max reads; "
              "proceeding to final assertion")

    asserts.assert_response(
        calibration_response,
        bytes.fromhex("71 01 F0 00 01"),
        mode="exact",
        label="Step 3: positive response for 31 01 F0 00 routine start",
    )
    print(f"Final calibration response HEX: {calibration_response.hex(' ').upper()}")

    # TEST CLEAN UP: No automatic rollback or mode restoration.
    # Operator handles post-calibration state per the approved recovery plan.
