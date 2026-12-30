"""Customer mode calibration parameter read negative check with LIN activation.

Knowledge base date: 2026-12-28.
Skill references:
  - SKILLS.md 4.7 lin.exchange (UDS diagnostic, default nad=111, timeout_s=3.0)
  - SKILLS.md 4.8 asserts.assert_response (prefix mode for negative response check)
  - SKILLS.md 4.4 lin.enter_customer_mode (explicit mode entry with approved plan)
  - SKILLS.md 2.1 lin_activation fixture (Kick LDF FM_Normal_LHZCU_LIN8, 10s warm-up)
  - ELECTRICAL_METER_SKILL.md is not used because meter hardware is not available.

Inputs: lin_bus and lin_activation fixtures; radar enters customer mode explicitly.
Returns: None on negative responses for both DID reads; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation):
    """Verify two calibration DIDs return negative responses in customer mode.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
        lin_activation: Completed 10-second radar warm-up; remains active
            through the test.
    Returns:
        None on matching negative responses; raises QaSkillError for transport
        or assertion errors.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.

    # TEST SETUP: Fixed communication parameters for this case.
    nad = 0x6F
    timeout_s = 3.0
    did_zero_degree = bytes.fromhex("22 60 01")
    did_full_angle = bytes.fromhex("22 60 00")
    negative_prefix = bytes.fromhex("7F")

    # TEST BODY: Explicitly enter customer mode before the diagnostic reads.
    print("Step: 1 - Enter customer mode as the required precondition")
    lin.enter_customer_mode(lin_bus, nad=nad, timeout_s=timeout_s)

    print("Step: 2 - Read 0-degree calibration parameter DID 0x6001")
    response_zero = lin.exchange(
        lin_bus, did_zero_degree, nad=nad, timeout_s=timeout_s,
    )
    asserts.assert_response(
        response_zero, negative_prefix, mode="prefix",
        label="Step 2: 0-degree calibration read returns negative response",
    )
    print(f"0-degree response HEX: {response_zero.hex(' ').upper()}")

    print("Step: 3 - Read full-angle calibration parameter DID 0x6000")
    response_full = lin.exchange(
        lin_bus, did_full_angle, nad=nad, timeout_s=timeout_s,
    )
    asserts.assert_response(
        response_full, negative_prefix, mode="prefix",
        label="Step 3: full-angle calibration read returns negative response",
    )
    print(f"Full-angle response HEX: {response_full.hex(' ').upper()}")

    # TEST CLEAN UP: No rollback; customer mode is the intended end state.
    # Current requirement does not specify a post-test mode restoration target.
    print("WARNING: average current range (30mA-100mA) is not verified "
          "because the electrical meter fixture is not available in this run")
    print("WARNING: negative response prefix check only confirms 7F start; "
          "NRC semantics are not interpreted by this case")