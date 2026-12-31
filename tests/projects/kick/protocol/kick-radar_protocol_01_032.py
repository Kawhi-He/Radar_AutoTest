"""Read internal software version via LIN diagnostic UDS service 22 F195.

Knowledge base check date: 2026-12-28.
Skill references:
  - SKILLS.md 4.7 lin.exchange: send UDS request and get full UDS response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 2.1 lin_activation fixture: Kick LDF FM_Normal_LHZCU_LIN8 six-slot schedule
    with KickSnsrDetnEnb_l=ON, 10 s warm-up, continuous cycle during test.
  - SKILLS.md 4.3 lin.read_software_version: legacy API returning 64-byte data for DID F195.

Selected interface: lin.exchange + asserts.assert_response (prefix + length),
because the requirement specifies the exact diagnostic frame 3C 7F 03 22 F1 95
and expects a positive response starting with 62 F1 95 followed by 64 data bytes.

Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, lin_activation):
    """Read software version DID 0xF195 and verify positive response structure.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
        lin_activation: Completed 10-second radar warm-up; remains active
            through the test.
    Returns:
        None on success; raises QaSkillError for transport or assertion errors.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.

    # TEST SETUP: Fixed communication parameters for this diagnostic case.
    nad = 0x6F
    timeout_s = 3.0
    request = bytes.fromhex("22 F1 95")
    expected_prefix = bytes.fromhex("62 F1 95")
    expected_total_length = 67  # 62 F1 95 + 64 data bytes = 67 bytes total UDS response

    # TEST BODY: Send UDS read by data identifier 0xF195 and check response.
    print("Step: 1 - Radar power-on and LIN activation completed by fixture")
    print("Precondition 'level road' is external; not automatically verified")

    print("Step: 2 - Send UDS 22 F1 95 to read internal software version")
    response = lin.exchange(
      lin_bus, request, nad=nad, timeout_s=timeout_s,
      wait_for_final_response=True,
    )

    print("Step: 3 - Verify positive response prefix 62 F1 95")
    asserts.assert_response(
        response,
        expected_prefix,
        mode="prefix",
        length=expected_total_length,
        label="Software version positive response (62 F1 95 + 64 bytes)",
    )

    print(f"Software version response HEX: {response.hex(' ').upper()}")
    print(f"Software version data (64 bytes) HEX: {response[3:].hex(' ').upper()}")

    # TEST CLEAN UP: No state changes; the fixture drains the LIN queue.