"""Radar supply voltage reading test across multiple modes (no lamp load).

Knowledge base check date: 2026-12-21.
Skill references:
  - SKILLS.md 4.7 lin.exchange: generic UDS request/response over LIN.
  - SKILLS.md 4.8 asserts.assert_response: exact/prefix/contains/masked matching.
  - SKILLS.md 4.5 lin.enter_fct_mode: legacy FCT entry with positive response check.
  - SKILLS.md 2.1 lin_bus fixture: framework-managed LIN session, no direct device access.
Scope: Read DID 0xF004 supply voltage in default, customer and dark-box calibration
  modes, then enter FCT mode. Mode changes are approved by the test engineer.
Author: Kawhi.He.
"""

import pytest

from qa_skills import asserts, lin


@pytest.mark.hardware
@pytest.mark.lin
def test(lin_bus):
    """Execute supply voltage reads and mode transitions per kick-radar_protocol_01_011.

    Args:
        lin_bus: Framework-owned LIN session; never created or closed here.
    Returns:
        None on all step matches; raises QaSkillError on transport or assertion
        failures. Voltage byte interpretation is intentionally not performed.
    Author: Kawhi.He.
    """
    # TEST SETUP: Communication parameters; power-on is handled externally.
    nad = 0x6F
    timeout_s = 3.0
    voltage_did_request = bytes.fromhex("22 F0 04")
    voltage_positive_prefix = bytes.fromhex("62 F0 04")
    customer_mode_request = bytes.fromhex("10 01")
    customer_mode_expected = bytes.fromhex("50 01")
    darkbox_mode_request = bytes.fromhex("10 61 52 24 64 59")
    darkbox_mode_expected = bytes.fromhex("50 61")

    # Precondition: radar powered on and on flat road; not verified by script.
    print("Step: 1 - Radar power-on and flat road are manual preconditions")
    print("Power control is not available in this Skill; operator confirms setup")

    # TEST BODY: Step 2 - read supply voltage before any mode change.
    print("Step: 2 - Read supply voltage DID F004 in default state")
    resp_default = lin.exchange(
        lin_bus, voltage_did_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        resp_default, voltage_positive_prefix, mode="prefix",
        label="Step 2: voltage read starts with 62 F0 04",
    )
    print(f"Voltage response (default state): {resp_default.hex(' ').upper()}")
    print("Voltage value interpretation is out of scope per approved requirement")

    # Step 3 - enter customer mode (SID 0x10 sub-function 0x01).
    print("Step: 3 - Enter customer mode with 10 01")
    resp_customer_entry = lin.exchange(
        lin_bus, customer_mode_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        resp_customer_entry, customer_mode_expected, mode="exact",
        label="Step 3: customer mode positive response 50 01",
    )

    # Step 4 - read supply voltage in customer mode.
    print("Step: 4 - Read supply voltage DID F004 in customer mode")
    resp_customer_volt = lin.exchange(
        lin_bus, voltage_did_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        resp_customer_volt, voltage_positive_prefix, mode="prefix",
        label="Step 4: voltage read starts with 62 F0 04 in customer mode",
    )
    print(f"Voltage response (customer mode): {resp_customer_volt.hex(' ').upper()}")

    # Step 5 - enter dark-box calibration mode (SID 0x10 sub-function 0x61 + data).
    print("Step: 5 - Enter dark-box calibration mode with 10 61 52 24 64 59")
    print("WARNING: this is a state-changing mode entry; risk reviewed by operator")
    resp_darkbox_entry = lin.exchange(
        lin_bus, darkbox_mode_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        resp_darkbox_entry, darkbox_mode_expected, mode="exact",
        label="Step 5: dark-box mode positive response 50 61",
    )

    # Step 6 - read supply voltage in dark-box calibration mode.
    print("Step: 6 - Read supply voltage DID F004 in dark-box calibration mode")
    resp_darkbox_volt = lin.exchange(
        lin_bus, voltage_did_request, nad=nad, timeout_s=timeout_s,
        wait_for_final_response=True,
    )
    asserts.assert_response(
        resp_darkbox_volt, voltage_positive_prefix, mode="prefix",
        label="Step 6: voltage read starts with 62 F0 04 in dark-box mode",
    )
    print(f"Voltage response (dark-box mode): {resp_darkbox_volt.hex(' ').upper()}")

    # Step 7 - enter FCT mode using the legacy business API.
    print("Step: 7 - Enter FCT mode and verify positive response")
    print("WARNING: requirement states expected response is '62' only; "
          "legacy enter_fct_mode validates its defined full positive response")
    lin.enter_fct_mode(lin_bus, nad=nad, timeout_s=timeout_s)

    # TEST CLEAN UP: No automatic rollback or mode restoration.
    # Operator returns the ECU to the required state per approved recovery plan.