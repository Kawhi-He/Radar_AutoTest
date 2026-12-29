"""Apply Kick radar activation to legacy FCT LIN protocol cases.

Author: Kawhi.He.
"""

import pytest


@pytest.fixture(autouse=True)
def activate_radar_for_fct_lin_cases(request):
    """Run the shared activation schedule for legacy FCT LIN tests.

    Args:
        request: Current pytest item and its markers.
    Returns:
        None; the activation fixture remains active through the test.
    Author: Kawhi.He.
    """
    is_fct_lin = (
        request.node.get_closest_marker("fct") is not None
        and request.node.get_closest_marker("lin") is not None
    )
    if is_fct_lin:
        request.getfixturevalue("lin_activation")
    yield
