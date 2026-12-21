"""Read the test version supplied by the platform runner. Author: Kawhi.He."""

import json
import os
from pathlib import Path


def _read_version(payload):
    """Extract a version without coercing malformed JSON values.

    Args: payload: Decoded runner parameter object.
    Returns: A stripped version string, or an empty string when absent.
    Author: Kawhi.He.
    """
    if not isinstance(payload, dict):
        raise ValueError("Runner parameters must be a JSON object")
    params = payload.get("params", {})
    if not isinstance(params, dict):
        raise ValueError("Runner params must be a JSON object")
    version = params.get("version")
    if version is None:
        return ""
    if not isinstance(version, str):
        raise ValueError("Runner params.version must be a string")
    return version.strip()


def read_test_version(config_path):
    """Read the platform test version, preferring current-task channels.

    Args: config_path: Local lab configuration used only as a final fallback.
    Returns: A (version, source) tuple; an absent version is an empty string.
    Raises: OSError or ValueError for unreadable/malformed supplied inputs.
    Author: Kawhi.He.
    """
    version = os.environ.get("QA_VERSION", "").strip()
    if version:
        return version, "QA_VERSION"

    params_file = os.environ.get("QA_PARAMS_FILE", "").strip()
    if params_file:
        with Path(params_file).open(encoding="utf-8-sig") as handle:
            version = _read_version(json.load(handle))
        if version:
            return version, "QA_PARAMS_FILE -> params.version"

    raw_params = os.environ.get("QA_PARAMS", "").strip()
    if raw_params:
        version = _read_version({"params": json.loads(raw_params)})
        if version:
            return version, "QA_PARAMS -> version"

    # A runner task must not silently pass using an old local version.
    if os.environ.get("QA_RUN_ID", "").strip():
        return "", "Current runner task has no version"

    path = Path(config_path)
    if not path.is_file():
        return "", "Local configuration is missing"
    with path.open(encoding="utf-8-sig") as handle:
        config = json.load(handle)
    if not isinstance(config, dict):
        raise ValueError("Lab configuration must be a JSON object")
    version = config.get("test_version")
    if version is not None and not isinstance(version, str):
        raise ValueError("Lab test_version must be a string")
    return (version or "").strip(), "Local configuration -> test_version"


def read_meter_com_port():
    """Read the electrical meter port supplied for the current runner task.

    Args:
        None. Reads QA_METER_COM_PORT, QA_PARAMS_FILE, or QA_PARAMS.
    Returns:
        A non-empty COM/serial port name.
    Raises:
        ValueError: A supplied parameter is malformed or the port is missing.
        OSError: A supplied parameter file cannot be read.
    Author: Kawhi.He.
    """
    direct = os.environ.get("QA_METER_COM_PORT", "").strip()
    if direct:
        return direct

    params_file = os.environ.get("QA_PARAMS_FILE", "").strip()
    if params_file:
        with Path(params_file).open(encoding="utf-8-sig") as handle:
            payload = json.load(handle)
        if not isinstance(payload, dict):
            raise ValueError("Runner parameters must be a JSON object")
        params = payload.get("params", {})
        if not isinstance(params, dict):
            raise ValueError("Runner params must be a JSON object")
        port = params.get("meterComPort")
        if port is not None:
            if not isinstance(port, str):
                raise ValueError("Runner params.meterComPort must be a string")
            if port.strip():
                return port.strip()

    raw_params = os.environ.get("QA_PARAMS", "").strip()
    if raw_params:
        params = json.loads(raw_params)
        if not isinstance(params, dict):
            raise ValueError("QA_PARAMS must be a JSON object")
        port = params.get("meterComPort")
        if port is not None:
            if not isinstance(port, str):
                raise ValueError("QA_PARAMS.meterComPort must be a string")
            if port.strip():
                return port.strip()

    raise ValueError(
        "Meter COM port is missing; platform task must provide "
        "params.meterComPort"
    )
