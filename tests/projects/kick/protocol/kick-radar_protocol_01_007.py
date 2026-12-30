"""Hardware version read using LIN diagnostic with FCT mode entry.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.2 lin.read_hardware_version (FCT required, 3-byte data)
  - SKILLS.md 4.5 lin.enter_fct_mode (mode change, approved)
  - SKILLS.md 4.4 lin.enter_customer_mode (post-test cleanup)
  - SKILLS.md 4.6 asserts.assert_equal (byte count check)
  - SKILLS.md 2.1 lin_bus fixture (framework-managed session)
Scope: Verify positive response format and 3-byte hardware version length.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Read hardware version after entering FCT mode and validate format.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on success; raises QaSkillError for communication or assertion
        failures. Only response format and 3-byte length are verified; no
        approved exact version value is compared.
    Author: Kawhi.He.
    """
    # TEST SETUP: Use default NAD and timeout per confirmed answers.
    nad = 0x7F
    timeout_s = 3.0
    print("Step: 1 - Precondition: radar powered and LIN ready (manual)")
    print("Power-on state is externally confirmed; not verified automatically")
    print(f"Communication: NAD={nad} (0x{nad:02X}), timeout_s={timeout_s}")

    # TEST BODY: Enter FCT mode first, then read hardware version.
    print("Step: 2 - Enter FCT mode to enable hardware version read")
    lin.enter_fct_mode(lin_bus, nad=nad, timeout_s=timeout_s)

    try:
        print("Step: 3 - Read hardware version via DID 0xF193")
        reading = lin.read_hardware_version(
            lin_bus, nad=nad, timeout_s=timeout_s,
        )
        print("Step: 4 - Assert response format and 3-byte data length")
        asserts.assert_equal(
            reading.did, 0xF193, label="Hardware version DID",
        )
        asserts.assert_equal(
            len(reading.data), 3, label="Hardware version byte count",
        )
        print(
            "Hardware version raw bytes: "
            f"{reading.data.hex(' ').upper()}"
        )
        print(
            "Hardware version text prefix: "
            f"{reading.text if reading.text is not None else 'None'}"
        )
    finally:
        # TEST CLEAN UP: Return to customer mode as approved.
        print("Step: 5 - Cleanup: return to customer mode")
        lin.enter_customer_mode(lin_bus, nad=nad, timeout_s=timeout_s)