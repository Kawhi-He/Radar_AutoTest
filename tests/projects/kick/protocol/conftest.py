"""Shared radar activation and warm-up for all Kick LIN protocol cases.

Author: Kawhi.He.
"""

import pytest


@pytest.fixture(autouse=True)
def activate_radar_before_protocol_case(lin_activation):
    """Activate the radar before each protocol test and keep it awake.

    Args:
        lin_activation: Session-bound activation schedule and warm-up fixture.
    Returns:
        None; the dependency remains active through the test teardown.
    Author: Kawhi.He.
    """
    yield
