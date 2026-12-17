"""Platform parameter smoke case; no device access. Author: Kawhi.He."""

import os


def test(platform_version):
    """Read and print the test version delivered by the current runner task.

    Args: platform_version: Framework fixture returning (version, source).
    Returns: None; fails when the current test version is missing.
    Author: Kawhi.He.
    """
    print("Step: Read the platform-supplied test version (not ECU firmware)")
    version, source = platform_version
    print(f"Version source: {source}")
    print(f"Current test version: {version or '<missing>'}")
    print(f"Platform run ID: {os.environ.get('QA_RUN_ID') or '<local>'}")
    assert version, (
        "No test version received. Check the platform version selection, "
        "QA_VERSION, QA_PARAMS_FILE and QA_PARAMS. For a local run, set "
        "test_version in the selected lab configuration."
    )
