import json
import logging
import sys
from pathlib import Path
from time import perf_counter, sleep

import pytest

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent))

from GenaraApi import UTA0504
from framework.runtime_params import (  # noqa: E402
    read_meter_com_port,
    read_test_version,
)
from framework.session import DeviceSession
from framework.kick_lin_activation import (  # noqa: E402
    KICK_LIN_NORMAL_SCHEDULE,
    KICK_LIN_SLOT_INTERVAL_S,
    KICK_LIN_WARMUP_S,
)
from qa_skills.electrical_meter import ElectricalMeter  # noqa: E402
from qa_skills import lin  # noqa: E402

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
def lin_activation(lin_bus):
    """Run the approved Kick LDF normal schedule around a test.

    Args:
        lin_bus: Framework-owned LIN session.
    Returns:
        None after a 10-second warm-up; the schedule remains active until the
        requesting test finishes.
    Raises:
        RuntimeError: If activation transmission fails during warm-up.
    Author: Kawhi.He.
    """
    logger.info(
        "Starting Kick LDF normal schedule (%d slots; %.0f-ms slot; "
        "%.0f-second warm-up)",
        len(KICK_LIN_NORMAL_SCHEDULE),
        KICK_LIN_SLOT_INTERVAL_S * 1000,
        KICK_LIN_WARMUP_S,
    )
    with lin.keep_active(
        lin_bus,
        KICK_LIN_NORMAL_SCHEDULE,
        interval_s=KICK_LIN_SLOT_INTERVAL_S,
    ):
        sleep(KICK_LIN_WARMUP_S)
        lin_bus.require_healthy()
        yield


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


@pytest.fixture(scope="session")
def electrical_meter(request, lab_config):
    """Open a separate read-only meter session without creating a UTA0504.

    Args:
        request: Pytest request used to honor the explicit offline option.
        lab_config: Optional local serial settings under electrical_meter.
    Returns:
        An open ElectricalMeter, closed when the session fixture ends.
    Author: Kawhi.He.
    """
    if request.config.getoption("--offline"):
        pytest.skip("Hardware tests are disabled by --offline")
    port = read_meter_com_port()
    settings = lab_config.get("electrical_meter", {})
    if not isinstance(settings, dict):
        raise ValueError("lab_config.electrical_meter must be a JSON object")
    meter = ElectricalMeter(
        port,
        baudrate=settings.get("baudrate", 9600),
        timeout_s=settings.get("timeout_s", 1.0),
    )
    try:
        yield meter
    finally:
        meter.close()
