"""Runnable data-driven LIN diagnostic seed. Author: Kawhi.He."""

import json
from pathlib import Path

import pytest

from qa_skills import QaSkillError, run_steps


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus, request, lin_activation=None):
    """Run the selected reviewed JSON using framework-owned communication.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
        request: Pytest request selecting JSON with --lin-case-file.
        lin_activation: Completed 10-second radar warm-up; remains active
            through the test.
    Returns:
        None on success; raises QaSkillError for input, transport or
        assertion errors.
    Author: Kawhi.He.
    """
    del lin_activation  # Fixture setup is the intended activation behavior.
    # TEST SETUP: Parse data only; never execute strings or grant JSON
    # permissions.
    path = request.config.getoption("--lin-case-file")
    path = (
        Path(path) if path else
        Path(__file__).with_name("lin_diagnostic_input.example.json")
    )
    try:
        with path.open(encoding="utf-8-sig") as handle:
            case = json.load(handle)
        if not isinstance(case, dict) or set(case) - {
            "case_id", "goal", "preconditions", "cleanup", "allowed_apis",
            "nad", "timeout_s", "steps"
        }:
            raise ValueError(
                "case must be an object with documented fields only"
            )
        for field in ("case_id", "goal", "cleanup"):
            if not isinstance(case[field], str) or not case[field].strip():
                raise ValueError(f"{field} must be a nonempty string")
        if (not isinstance(case["preconditions"], list)
            or not case["preconditions"]
                or any(not isinstance(value, str) or not value.strip()
                       for value in case["preconditions"])):
            raise ValueError(
                "preconditions must be a nonempty list of strings"
            )
        if case["allowed_apis"] != ["run_steps"]:
            raise ValueError("this seed requires allowed_apis=['run_steps']")
        steps = case["steps"]
    except Exception as exc:
        raise QaSkillError(
            "UTA0504/LIN", "load_diagnostic_case", str(exc)
        ) from exc

    # TEST BODY: Use the default read/write policy, not JSON policy.
    print(f"Case: {case['case_id']}; goal={case['goal']}; source={path}")
    print(
        "Preconditions require external confirmation; "
        "not automatically verified"
    )
    run_steps(
        lin_bus, steps, nad=case.get("nad", 111),
        timeout_s=case.get("timeout_s", 3.0),
    )

    # TEST CLEAN UP: No implicit rollback. Fixture handles session queue
    # cleanup. Review the declared cleanup externally; it is not executable
    # instructions.
