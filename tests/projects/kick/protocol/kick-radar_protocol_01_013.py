"""Write distance index parameter and verify positive response.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN diagnostic.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.6 asserts.assert_equal: generic equality assertion.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session; no direct device access.
Preconditions (manual): level road, radar powered, corner reflector at 40 cm facing antenna center,
write operation approved by test engineer.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Write distance index 0x06 to DID 0x6001 and verify positive response.

    Args:
        lin_bus: Framework-owned LIN session; do not open or close it here.
    Returns:
        None on successful positive response; raises QaSkillError on any failure.
    Author: Kawhi.He.
    """
    # TEST SETUP: Communication parameters; power and bench setup are manual.
    nad = 0x6F
    timeout_s = 3.0
    read_target_count_request = bytes.fromhex("22 60 00")
    write_index_request = bytes.fromhex("2E 60 01 06")
    expected_write_response = bytes.fromhex("6E 60 01")
    read_count = 10

    # TEST BODY: Preconditions are manual; script does not control power or reflector.
    print("Step: 1 - Manual preconditions: radar powered, corner reflector at 40 cm, level road")
    print("Power-on health and current stall check are manual observations, not verified here")

    print(f"Step: 2 - Read target count {read_count} times before writing index")
    for i in range(1, read_count + 1):
        response = lin.exchange(
            lin_bus, read_target_count_request, nad=nad, timeout_s=timeout_s,
        )
        print(f"  Read {i}/{read_count}: {response.hex(' ').upper()}")

    print("Step: 3 - Write distance index 0x06 to DID 0x6001; expect positive response 6E 60 01")
    write_response = lin.exchange(
        lin_bus, write_index_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        write_response, expected_write_response, mode="exact",
        label="Step 3: write distance index positive response",
    )

    # TEST CLEAN UP: No automatic rollback or mode change.
    # Operator handles any unintended state using an approved recovery plan.