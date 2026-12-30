"""Read internal software version via LIN and verify the requested negative response.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: sends UDS request, returns full UDS response bytes.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed session; no raw frame access.
Inputs: Powered radar ECU on LIN; NAD=0x7F, request SID 22 F1 96.
Returns: None on exact negative response match; raises QaSkillError otherwise.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Send 22 F1 96 and verify the exact negative response 7F 22 31.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on matching the requested negative response bytes.
        Raises QaSkillError for transport or assertion failures.
    Author: Kawhi.He.
    """
    # TEST SETUP: Preconditions are externally confirmed.
    nad = 0x7F
    timeout_s = 3.0
    request_hex = "22 F1 96"
    expected_hex = "7F 22 31"

    # TEST BODY: Send the read request and match the exact negative response.
    print("Step: 1 - Radar power-on is a manual precondition, not verified here")
    print("Preconditions require external confirmation; not automatically verified")

    print("Step: 2 - Send UDS 22 F1 96 and expect exact negative response 7F 22 31")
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
        label="Step 2: exact negative response for read F196",
    )
    print(f"Response HEX: {response.hex(' ').upper()}")

    # TEST CLEAN UP: No state changes; fixture handles queue cleanup.
    # No automatic power-off or mode restoration.