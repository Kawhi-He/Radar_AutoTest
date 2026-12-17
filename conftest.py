import json
import logging
import sys
from pathlib import Path
from time import perf_counter

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from GenaraApi import UTA0504
from framework.runtime_params import read_test_version  # noqa: E402
from framework.session import DeviceSession

pytest_plugins = ["framework.case_logging"]

logger = logging.getLogger(__name__)


def pytest_addoption(parser):
    parser.addoption("--offline", action="store_true",
                     help="Skip hardware fixtures without opening a device")
    parser.addoption("--lin-case-file", default=None,
                     help="Path to a reviewed generic LIN diagnostic case JSON")
    parser.addoption("--lab-config", default=str(ROOT / "config.json"), help="Path to lab JSON configuration")


def pytest_configure(config):
    if hasattr(config, "workerinput") or getattr(config.option, "numprocesses", None) not in (None, 0, "0"):
        raise pytest.UsageError("Parallel workers are not supported for the single-device framework")


@pytest.fixture(scope="session")
def lab_config(request):
    path = Path(request.config.getoption("--lab-config"))
    with path.open(encoding="utf-8") as config_file:
        return json.load(config_file)


@pytest.fixture(scope="session")
def platform_version(request):
    """Expose the platform test version without opening any hardware.

    Args: request: Pytest request containing the selected lab config path.
    Returns: A (version, source) tuple from the runner or local configuration.
    Author: Kawhi.He.
    """
    return read_test_version(request.config.getoption("--lab-config"))


@pytest.fixture(scope="session")
def device_session(request, lab_config):
    if request.config.getoption("--offline"):
        pytest.skip("Hardware tests are disabled by --offline")
    device = UTA0504(device_index=lab_config["device_index"], dll_dir=lab_config.get("dll_dir"))
    session = DeviceSession(device, lin_channel=lab_config["lin_channel"],
                            lin_bitrate=lab_config["lin_bitrate"])
    try:
        session.connect()
        yield session
    finally:
        session.close()
        logger.info("Device session closed")


@pytest.fixture
def lin_bus(device_session):
    started = perf_counter()
    device_session.drain_lin()
    logger.info("Case setup completed in %.3fs", perf_counter() - started)
    try:
        yield device_session
    finally:
        if device_session.healthy:
            device_session.drain_lin()
        else:
            logger.error("Skipping queue drain because device session is unhealthy")


@pytest.fixture
def can_bus(device_session, lab_config):
    device_session.prepare_can(lab_config["can_channel"], lab_config["can_bitrate"],
                               lab_config["can_termination"])
    try:
        yield device_session.device
    finally:
        if device_session.healthy:
            device_session.clear_can()
        else:
            logger.error("Skipping CAN buffer clear because device session is unhealthy")
