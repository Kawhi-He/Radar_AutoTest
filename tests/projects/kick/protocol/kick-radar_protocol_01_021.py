"""FCT mode dark-box 0-degree calibration read restriction test.

Knowledge base date: 2026-12-28; SKILLS.md sections: 4.7 lin.exchange,
4.8 asserts.assert_response, 2.1 lin_activation fixture.
Inputs: lin_bus, lin_activation; mode change uses default
allow_state_change=True and requires manual review before execution.
Returns: None on all expected matches; raises QaSkillError on any mismatch.
Author: Kawhi.He.
"""

import time

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation):
    """Verify dark-box mode entry and restricted DID read.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close here.
        lin_activation: Completed 10-second radar warm-up; remains active.
    Returns:
        None on success; raises QaSkillError for transport or assertion errors.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture provides the required warm-up and keep-alive.

    # TEST SETUP: Fixed communication parameters.
    nad = 0x6F
    timeout_s = 3.0
    post_mode_wait_s = 2.0

    # TEST BODY
    print("Step: 1 - Radar wake-up completed by lin_activation fixture")
    print("Wake-up health is provided by the activation fixture warm-up; "
          "current measurement removed per instruction")

    print("Step: 2 - Enter dark-box mode with UDS 10 62 52 24 64 59")
    print("WARNING: this is a mode change request; manual risk review "
          "and approved recovery plan are required before execution")
    mode_response = lin.exchange(
        lin_bus, bytes.fromhex("10 62 52 24 64 59"),
        nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        mode_response, bytes.fromhex("50 62"), mode="prefix",
        label="Step 2: dark-box mode positive response prefix",
    )

    print(f"Step: 2.1 - Wait {post_mode_wait_s} s after entering dark-box mode")
    time.sleep(post_mode_wait_s)

    print("Step: 3 - Read 0-degree calibration parameter DID 0x6001")
    read_response = lin.exchange(
        lin_bus, bytes.fromhex("22 60 01"),
        nad=nad, timeout_s=timeout_s,
    )
    print("WARNING: expecting a negative response for a read request; "
          "checking literal bytes only, not interpreting business reason")
    asserts.assert_response(
        read_response, bytes.fromhex("7F 22"), mode="prefix",
        label="Step 3: read DID 0x6001 negative response prefix",
    )

    # TEST CLEAN UP: No automatic mode restoration; operator follows
    # the approved recovery plan for dark-box mode exit.