"""Verify SN stability without changing the manually powered device state.

Args:
    None. Pytest supplies the framework fixtures to the test function.
Returns:
    None. Failed configuration or checks raise QaSkillError.
Author: Kawhi.He.
"""

import math

import pytest

from qa_skills import QaSkillError, asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test_sn_stability(lin_bus, lab_config, lin_activation=None):
    """Read two complete SN values in the current mode and compare all bytes.

    Preconditions: Manually power and wire the device; its current mode must
    support SN reads. This test neither selects nor restores a device mode.

    Args:
        lin_bus: Framework-owned LIN session; never opened or closed here.
        lab_config: Lab JSON with optional skills_readonly.nad and timeout_s.
        lin_activation: Completed 10-second activation warm-up; remains active
            through the test.
    Returns:
        None on success. Configuration or check failures raise QaSkillError;
        read failures propagate unchanged. This is not manufacturing proof.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.
    # TEST SETUP: Validate local settings without changing device state.
    try:
        settings = lab_config.get("skills_readonly", {})
        if not isinstance(settings, dict):
            raise ValueError("skills_readonly must be a JSON object")
        nad = settings.get("nad", 111)
        timeout_s = settings.get("timeout_s", 3.0)
        if (
            isinstance(nad, bool)
            or not isinstance(nad, int)
            or not 0 <= nad <= 255
        ):
            raise ValueError("nad must be a JSON integer in 0..255")
        if (
            isinstance(timeout_s, bool)
            or not isinstance(timeout_s, (int, float))
            or not math.isfinite(timeout_s)
            or timeout_s <= 0
        ):
            raise ValueError("timeout_s must be finite, positive seconds")
    except Exception as exc:
        raise QaSkillError(
            "UTA0504/LIN", "validate_readonly_case_config", str(exc)
        ) from exc

    # TEST BODY: Two successful reads, not an outer failure-retry loop.
    # Each call receives its own cooperative budget, not a hard deadline.
    first = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
    second = lin.read_sn(lin_bus, nad=nad, timeout_s=timeout_s)
    asserts.assert_equal(first.did, 0xF100, label="First SN data identifier")
    asserts.assert_equal(second.did, 0xF100, label="Second SN data identifier")
    asserts.assert_equal(len(first.data), 23, label="First SN byte count")
    asserts.assert_equal(len(second.data), 23, label="Second SN byte count")
    asserts.assert_equal(
        second.data, first.data, label="SN stability across two reads"
    )

    # TEST CLEAN UP: No state changes to undo; the fixture owns queue cleanup.
    # No fixed SN is required or compared, even if configured elsewhere.
