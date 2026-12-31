"""Read customer software version via DID 0xF189 in customer mode.

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN diagnostic.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked byte matching.
  - SKILLS.md 4.4 lin.enter_customer_mode: enter customer mode with positive response confirmation.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session, no direct device access.
Selected interface: lin.exchange + asserts.assert_response; UDS request 22 F1 89,
expected positive response prefix 62 F1 89 and total payload length 7 bytes
(3-byte header + 4-byte data).

Inputs: Powered radar ECU on LIN, customer mode entry approved, lin_bus fixture.
Returns: None on successful response match; raises QaSkillError on any failure.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Read customer software version DID 0xF189 and verify prefix and length.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on success; raises QaSkillError for transport or assertion errors.
        The 4 data bytes are not compared to an approved expected value.
    Author: Kawhi.He.
    """
    # TEST SETUP: Communication parameters; power-on is a manual precondition.
    nad = 0x6F
    timeout_s = 3.0
    did_request = bytes.fromhex("22 F1 89")
    expected_prefix = bytes.fromhex("62 F1 89")
    expected_response_length = 7  # 62 F1 89 + data1..data4 = 7 bytes total

    print("Step: 1 - Radar power-on is a manual precondition, not automated")
    print("Precondition 'flat road surface' is an environmental requirement, "
          "not verified by this LIN script")

    # TEST BODY: Ensure customer mode then read the requested DID.
    print("Step: 2 - Enter customer mode before reading DID 0xF189")
    lin.enter_customer_mode(lin_bus, nad=nad, timeout_s=timeout_s)

    print("Step: 3 - Send UDS read request 22 F1 89 and verify positive response")
    response = lin.exchange(
        lin_bus, did_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        response, expected_prefix, mode="prefix",
        length=expected_response_length,
        label="Step 3: DID F189 response starts with 62 F1 89 and is 7 bytes total",
    )
    data_bytes = response[3:]
    print(f"Customer software version data HEX: {data_bytes.hex(' ').upper()}")
    print("NOTE: data1..4 are arbitrary; no approved expected value is compared here")

    # TEST CLEAN UP: No mode rollback is performed; ECU stays in customer mode.
    # The fixture handles LIN receive queue cleanup after the test.