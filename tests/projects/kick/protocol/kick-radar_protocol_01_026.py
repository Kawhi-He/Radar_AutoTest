"""Customer mode restore default value negative verification using LIN diagnostic.

Knowledge base date: 2026-12-28.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and get full response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 2.1 lin_activation fixture: Kick LDF FM_Normal_LHZCU_LIN8 six-slot schedule with 10s warm-up.
  - SKILLS.md 4.4 lin.enter_customer_mode: enter customer mode with confirmed positive response.
Selected interface: lin.enter_customer_mode + lin.exchange + asserts.assert_response.

Inputs: Powered radar, lin_bus and lin_activation fixtures; customer mode entry and 2E 6000 write request are enabled by default.
Returns: None on matching negative response; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation):
    """Verify restore default value returns negative in customer mode.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
        lin_activation: Completed 10-second radar warm-up; remains active
            through the test.
    Returns:
        None on matching the approved negative response bytes; raises
        QaSkillError for transport or assertion errors.
        Matching 7F 2E 33 only verifies the literal bytes, not the
        semantic reason for rejection.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.

    # TEST SETUP: Fixed communication parameters for this approved case.
    nad = 0x6F
    timeout_s = 3.0

    # TEST BODY: Preconditions are externally confirmed.
    print("Step: 1 - Radar powered and LIN activated by fixture")
    print("Radar power-on health is a manual precondition, not verified here")

    print("Step: 2 - Enter customer mode (exit dark box calibration mode)")
    lin.enter_customer_mode(lin_bus, nad=nad, timeout_s=timeout_s)

    print("Step: 3 - Attempt restore default value (2E 60 00) in customer mode")
    print("WARNING: request SID is 2E; expected negative response echoes 2E with NRC 33. "
          "Checking literal bytes only, not proving semantic rejection reason.")
    restore_response = lin.exchange(
        lin_bus,
        bytes.fromhex("2E 60 00"),
        nad=nad,
        timeout_s=timeout_s,
    )
    asserts.assert_response(
        restore_response,
        bytes.fromhex("7F 2E 33"),
        mode="exact",
        label="Step 3: restore default value returns negative 7F 2E 33",
    )
    print(f"Restore response HEX: {restore_response.hex(' ').upper()}")

    # TEST CLEAN UP: No implicit rollback; fixture handles session queue cleanup.
    # Operator handles unexpected state changes using an approved recovery plan.