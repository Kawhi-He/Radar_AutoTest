"""Run on a powered lab bench; use --log-cli-level=INFO for flash progress."""

import logging
from pathlib import Path
from time import time_ns

import pytest

logger = logging.getLogger(__name__)


@pytest.mark.hardware
@pytest.mark.lin
@pytest.mark.upgrade
def test_upgrade_01_001(lin_bus, lab_config, request):
    config = lab_config["upgrade"]
    firmware_file = config["firmware_file"]
    log_file = Path(__file__).resolve().parents[1] / "log" / f"sdk_upgrade_{time_ns()}.csv"
    options = {
        key: config[key]
        for key in (
            "send_id", "receive_id", "enhanced_checksum", "frame_interval_ms",
            "node", "firmware_type", "poll_timeout_ms", "verify_intermediate",
            "post_flash_wait_s",
        )
        if key in config
    }

    request.node.user_properties.append(("upgrade_log", str(log_file)))
    logger.info("Starting LIN firmware flash: %s; frame log: %s", firmware_file, log_file)
    result = lin_bus.device.lin_upgrade(
        lin_bus.lin_channel, firmware_file, log_file=str(log_file), **options
    )
    request.node.user_properties[-1] = ("upgrade_log", result["log_file"])
    request.node.user_properties.extend([
        ("firmware_bytes", result["bytes"]),
        ("firmware_blocks", result["blocks"]),
        ("response_warnings", result["response_warnings"]),
    ])
    logger.info("LIN flash sequence finished: %s bytes, %s blocks; application boot not verified",
                result["bytes"], result["blocks"])
    logger.warning("Placeholder: power-off step not executed")
    logger.warning("Placeholder: kick gesture step not executed")
    if result["response_warnings"]:
        pytest.fail(f"Flash sequence sent, but {result['response_warnings']} LIN replies remain unverified; "
                    f"check {result['log_file']} before operating the radar")
