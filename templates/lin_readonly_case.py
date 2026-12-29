"""Runnable seed for AI-generated read-only LIN cases.

Inputs: lin_bus/lab_config fixtures and optional skills_readonly JSON settings.
Returns: None on success; QaSkillError on invalid settings or failed checks.
Author: Kawhi.He.
"""

import math

import pytest

from qa_skills import QaSkillError, asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test_generated_readonly_sn(lin_bus, lab_config, lin_activation=None):
    """Read SN twice, verify stable bytes and optionally an approved exact SN.

    Args:
        lin_bus: Framework-owned LIN session; never open/close it in this case.
        lab_config: Framework JSON; optional skills_readonly settings.
        lin_activation: Completed 10-second radar warm-up; remains active
            through the test.
    Returns:
        None on success. Raises QaSkillError for setup or assertion failures.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.
    # TEST SETUP: Validate settings before communication.
    # No hidden mode switch.
    device = "UTA0504/LIN"
    try:
        settings = lab_config.get("skills_readonly", {})
        if not isinstance(settings, dict):
            raise ValueError("skills_readonly must be a JSON object")
        nad = settings.get("nad", 111)
        timeout_s = settings.get("timeout_s", 3.0)
        if (
            isinstance(nad, bool) or not isinstance(nad, int)
            or not 0 <= nad <= 255
        ):
            raise ValueError("nad must be a JSON integer in 0..255")
        if (
            isinstance(timeout_s, bool)
            or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s) or timeout_s <= 0
        ):
            raise ValueError(
                "timeout_s must be finite and positive, in seconds"
            )
        expected_hex = settings.get("expected_sn_hex")
        expected_sn = None
        if expected_hex is not None:
            if not isinstance(expected_hex, str):
                raise ValueError("expected_sn_hex must be a string")
            expected_sn = bytes.fromhex(expected_hex)
            if len(expected_sn) != 23:
                raise ValueError(
                    "expected_sn_hex must encode exactly 23 bytes"
                )
    except Exception as exc:
        raise QaSkillError(
            device, "validate_readonly_case_config", str(exc)
        ) from exc

    # TEST BODY: Only read; each operation has an explicit response budget.
    print("Step: Read and save the complete current-device SN")
    first = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
    print("Step: Read the current-device SN again without state changes")
    second = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
    print("Step: Verify the data identifier, byte count and SN stability")
    asserts.assert_equal(first.did, 0xF100, label="SN data identifier")
    asserts.assert_equal(len(first.data), 23, label="SN byte count")
    asserts.assert_equal(
        second.data, first.data, label="SN stability across two reads"
    )
    if expected_sn is not None:
        print("Step: Compare the SN with the approved expected value")
        asserts.assert_equal(
            first.data, expected_sn, label="Approved device SN"
        )

    # TEST CLEAN UP: No writes or mode changes to restore.
    # Fixture drains the queue.
