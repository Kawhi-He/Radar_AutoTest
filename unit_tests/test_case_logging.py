"""Offline per-case transcript integration checks. Author: Kawhi.He."""

import re
from pathlib import Path

import pytest

pytest_plugins = ["pytester"]


@pytest.mark.parametrize("capture", ["no", "fd", "sys"])
def test_transcripts_cover_all_phases_and_failures(pytester, capture):
    root = Path(__file__).resolve().parents[1]
    pytester.makeconftest(
        f"import sys\nsys.path.insert(0, {str(root)!r})\n"
        "pytest_plugins = ['framework.case_logging']\n"
    )
    pytester.makeini("[pytest]\n")
    pytester.makepyfile(test_cases='''
import logging
import sys
import pytest
from qa_skills import asserts

@pytest.fixture
def prepared():
    print("fixture setup record")
    yield
    print("fixture cleanup record")

def test_pass(prepared):
    print("Step: Read the device")
    print("LIN Send: 3C 6F 03 22 F1 00 FF FF FF")
    print("LIN Receive: 6F 03 7F 22 31 FF FF FF")
    transport = logging.getLogger("transport")
    transport.setLevel(logging.INFO)
    transport.info("actual TX and RX event")
    print("device diagnostic stderr", file=sys.stderr)
    print("partial output", end="")

def test_fail():
    print("Step: Compare approved SN")
    asserts.assert_equal(b"wrong", b"approved", label="Device SN")

@pytest.fixture
def bad_setup():
    raise RuntimeError("device connection failed")

def test_setup_error(bad_setup):
    pass

@pytest.fixture
def bad_cleanup():
    yield
    raise RuntimeError("device cleanup failed")

def test_teardown_error(bad_cleanup):
    print("body succeeded but cleanup must not be PASS")

@pytest.mark.skip(reason="hardware not enabled")
def test_skip():
    pass

@pytest.mark.parametrize("value", [1, 2])
def test_parameters(value):
    assert value in (1, 2)

def test_capture_fixture(capsys):
    print("fixture-captured line")
    assert "fixture-captured line" in capsys.readouterr().out
''')
    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "--capture", capture,
        "--case-log-dir", "case-logs", "-q", "--junitxml=result.xml",
    )
    result.assert_outcomes(passed=5, failed=1, errors=2, skipped=1)
    paths = sorted(path for path in (pytester.path / "case-logs").glob("*.log")
                   if not path.name.endswith(".details.log"))
    assert len(paths) == 8
    for path in paths:
        assert re.fullmatch(r"\d{8}_\d{6}_\d{6}_test_cases\.log", path.name)
        lines = path.read_text(encoding="utf-8").splitlines()
        assert lines
        assert all(
            re.match(r"\[\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2},\d{3}\]", line)
            for line in lines
        )
        assert "TEST END; Duration:" in lines[-1]
    texts = [path.read_text(encoding="utf-8") for path in paths]
    passed = next(
        text for text in texts
        if "Node ID: test_cases.py::test_pass\n" in text
    )
    for token in ("fixture setup record", "fixture cleanup record",
                  "Test Step 1", "LIN Send:", "LIN Receive:",
                  "actual TX and RX event", "device diagnostic stderr",
                  "partial output", "Status test_cases: PASS"):
        assert token in passed
    failure = next(
        text for text in texts
        if "Node ID: test_cases.py::test_fail\n" in text
    )
    for token in ("expected=b'approved'", "actual=b'wrong'", "Device SN",
                  "QaSkillError", "TRACEBACK", "Status test_cases: FAIL"):
        assert token in failure
    assert "RESULT SUMMARY" in failure
    assert "First failure: call; QaSkillError" in failure
    assert "Test Step 1: Compare approved SN" in failure
    assert "================== 【STEP 1】" in failure
    assert "Test Step 1: Step:" not in failure
    assert len(failure.splitlines()) < 100
    assert "def assert_equal(" not in failure
    details = list((pytester.path / "case-logs").glob("*.details.log"))
    assert details == []
    assert "Detailed evidence:" not in failure
    for test, reason in (("test_setup_error", "device connection failed"),
                         ("test_teardown_error", "device cleanup failed")):
        text = next(
            text for text in texts
            if f"Node ID: test_cases.py::{test}\n" in text
        )
        assert reason in text
        assert "Status test_cases: FAIL" in text
    skipped = next(
        text for text in texts
        if "Node ID: test_cases.py::test_skip\n" in text
    )
    assert "Status test_cases: SKIP" in skipped
    assert "hardware not enabled" in skipped
    report = (pytester.path / "result.xml").read_text(encoding="utf-8")
    assert 'name="case_log"' in report


def test_log_metadata_uses_allowlist_not_credentials(pytester):
    root = Path(__file__).resolve().parents[1]
    pytester.makeconftest(
        f"import sys\nsys.path.insert(0, {str(root)!r})\n"
        "pytest_plugins = ['framework.case_logging']\n"
        "def pytest_addoption(parser):\n"
        "    parser.addoption('--lab-config', default='lab.json')\n"
    )
    (pytester.path / "lab.json").write_text(
        '{"device_index": 0, "lin_channel": 1, "lin_bitrate": 19200, '
        '"api_key": "DO_NOT_PRINT_SECRET", "sim_puk": "PRIVATE_PUK"}',
        encoding="utf-8",
    )
    pytester.makepyfile("def test_basic():\n    print('hello')\n")
    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "-q",
    )
    result.assert_outcomes(passed=1)
    text = next((pytester.path / "log").glob("*.log")).read_text(
        encoding="utf-8",
    )
    assert "lin_bitrate=19200" in text
    assert "DO_NOT_PRINT_SECRET" not in text
    assert "PRIVATE_PUK" not in text


def test_single_log_has_step_results_without_frame_noise(pytester):
    """Check compact summaries using a fake exchange, never real hardware.

    Args: pytester: Isolated pytest subprocess workspace.
    Returns: None on expected compact failure reporting in a single file.
    Author: Kawhi.He.
    """
    root = Path(__file__).resolve().parents[1]
    pytester.makeconftest(
        f"import sys\nsys.path.insert(0, {str(root)!r})\n"
        "pytest_plugins = ['framework.case_logging']\n"
    )
    pytester.makeini("[pytest]\n")
    pytester.makepyfile(test_steps='''
import logging
from qa_skills import steps

def test_steps(monkeypatch):
    def fake_exchange(*args, **kwargs):
        print("[LIN exchange] NAD=6F; request=22 F1 00; timeout_s=3.0")
        print("[LIN exchange] response=7F 2E 13; elapsed_s=0.01")
        logging.getLogger("GenaraApi.GeneralMethods").info(
            "LIN RX channel=0 ID=0x3D data=6F 03 7F 2E 13 FF FF FF")
        return bytes.fromhex("7F 2E 13")
    monkeypatch.setattr(steps, "exchange", fake_exchange)
    steps.run_steps(object(), [
        {"name": "Read", "request_hex": "22 F1 00",
         "expect": {"mode": "prefix", "value_hex": "7F"}},
        {"name": "Write", "request_hex": "2E F1 00",
         "expect": {"mode": "contains", "value_hex": "7F 22"}},
        {"name": "Not reached", "request_hex": "22 F1 00",
         "expect": {"mode": "prefix", "value_hex": "62"}},
    ], allow_state_change=True)
''')
    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "-q", "-s",
    )
    result.assert_outcomes(failed=1)
    paths = list((pytester.path / "log").glob("*.log"))
    main = next(path for path in paths
                if not path.name.endswith(".details.log"))
    assert len(paths) == 1
    text = main.read_text(encoding="utf-8")
    for token in ("1/3 PASS", "2/3 FAIL", "actual=7F 2E 13",
                  "[Steps Not Run] 1", "First failure:", "RESULT SUMMARY"):
        assert token in text
    assert "LIN RX channel=" not in text
    assert "【SEND】 UDS NAD=6F; request=22 F1 00" in text
    assert "【RECV】 UDS response=7F 2E 13" in text
    assert "【EXPECT】 UDS: 7F 22" in text
    assert "【STEP 2】" in text
    assert "【RESULT】 2/3 FAIL" in text
    assert "[LIN exchange]" not in text
    assert "Detailed evidence:" not in text
    assert "Test Step 3:" not in text
