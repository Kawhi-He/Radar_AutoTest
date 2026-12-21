"""Verify the 30-second average current against the approved lower bound.

Reads only the SUI-201 meter through the public electrical-meter Skill.
The platform must provide the meter COM port as params.meterComPort.
Author: Kawhi.He.
"""

import pytest

from qa_skills import average_current, asserts


@pytest.mark.electrical_meter
def test_30_second_average_current_exceeds_1ma(electrical_meter):
    """Measure average current for 30 seconds and require more than 1 mA.

    Args:
        electrical_meter: Framework-owned SUI-201 serial meter fixture.
    Returns:
        None when the 30-second arithmetic mean exceeds 1 mA; otherwise
        raises QaSkillError through the public assertion Skill.
    Author: Kawhi.He.
    """
    duration_s = 30.0
    sample_interval_s = 1.0
    minimum_current_a = 0.001

    print(
        "Step: Read SUI-201 current samples over a 30-second window "
        "using the documented >>GetVal command"
    )
    stats = average_current(
        electrical_meter,
        duration_s,
        sample_interval_s=sample_interval_s,
    )
    print(
        "30-second current statistics: "
        f"average={stats.average:.6f} A; "
        f"minimum={stats.minimum:.6f} A; "
        f"maximum={stats.maximum:.6f} A; "
        f"samples={stats.sample_count}; "
        f"requested_window={stats.duration_s:.1f} s"
    )

    asserts.assert_equal(stats.unit, "A", label="Current unit")
    asserts.assert_equal(stats.duration_s, duration_s, label="Sampling window")
    assert stats.sample_count > 0, "No current samples were collected"
    assert stats.average > minimum_current_a, (
        f"Expected average current > {minimum_current_a:.6f} A (1 mA); "
        f"actual={stats.average:.6f} A"
    )
