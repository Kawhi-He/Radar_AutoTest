"""Per-case pytest transcripts with event timestamps. Author: Kawhi.He.

Only Python output and logging records are live-timestamped. Native processes
must emit their own timestamps; report-only capture is explicitly labelled.
"""

import json
import logging
import platform
import re
import sys
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from time import perf_counter

import pytest

_STATE = pytest.StashKey()


class CaseTranscript:
    """Own one UTF-8 transcript without retaining secrets from configuration.

    Args:
        item: Pytest item identifying the script, node and configuration.
    Returns:
        A transcript with an exclusive file name and independently timed lines.
    Author: Kawhi.He.
    """

    def __init__(self, item):
        self.started = perf_counter()
        self.lock = threading.RLock()
        self.step = 0
        self.phase = "setup"
        self.reports = []
        self.first_failure = None
        self.step_results = []
        self.case_id = Path(str(item.path)).stem
        safe_id = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", self.case_id)[:120]
        directory = Path(item.config.getoption("--case-log-dir"))
        if not directory.is_absolute():
            directory = Path(item.config.rootpath) / directory
        directory.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        self.path = directory / f"{stamp}_{safe_id}.log"
        self.stream = self.path.open("x", encoding="utf-8", buffering=1)
        self.handler = _CaseHandler(self)
        self.write("INFO", "Test Case")
        self.write("INFO", f"Case Number: {self.case_id}")
        self.write("INFO", f"Node ID: {item.nodeid}")
        self.write("INFO", f"Script name: {item.path}")
        summary = (getattr(item.obj, "__doc__", None) or "").strip()
        self.write(
            "INFO",
            f"Case Summary: "
            f"{summary.splitlines()[0] if summary else item.name}",
        )
        self.write("INFO", f"Host: {platform.node()}; OS: {platform.system()}")
        self.write(
            "INFO",
            f"Python: {platform.python_version()}; "
            f"pytest: {pytest.__version__}",
        )
        self.write(
            "INFO", f"Time zone: {datetime.now().astimezone().tzname()}",
        )
        self.write(
            "INFO", "Start the Test; timestamps are host-local event times",
        )
        self.write("INFO", f"Log file: {self.path}")
        self._write_lab_config(item)
        for option in ("--offline",):
            try:
                value = item.config.getoption(option)
            except ValueError:
                continue
            self.write("INFO", f"Runtime: {option}={value}")

    def _write_lab_config(self, item):
        """Record only approved lab fields, never dump arbitrary JSON.

        Args: item: Current pytest item.
        Returns: None; malformed configuration is handled by its own fixture.
        Author: Kawhi.He.
        """
        try:
            path = item.config.getoption("--lab-config")
        except ValueError:
            return
        self.write("INFO", f"Lab config: {path}")
        try:
            config = json.loads(Path(path).read_text(encoding="utf-8"))
            for name in ("device_index", "lin_channel", "lin_bitrate",
                         "can_channel", "can_bitrate"):
                value = config.get(name)
                if (
                    isinstance(value, (int, float))
                    and not isinstance(value, bool)
                ):
                    self.write("INFO", f"Test Bed: {name}={value}")
        except (OSError, ValueError, AttributeError):
            self.write("WARNING", "Lab metadata unavailable; see setup result")

    def write(self, level, text, *, created=None):
        """Write timestamped lines, flushing each line to survive interruption.

        Args:
            level: Event label such as INFO, STDOUT or ERROR.
            text: Event message, possibly multiline.
            created: Optional logging event epoch time.
        Returns: None. File-write failures are not silently discarded.
        Author: Kawhi.He.
        """
        with self.lock:
            if self.stream.closed:
                return
            now = (
                datetime.now() if created is None
                else datetime.fromtimestamp(created)
            )
            stamp = now.strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]
            for line in str(text).splitlines():
                if not line.strip():
                    continue
                if (level in ("STDOUT", "STDERR")
                        and line.strip().startswith(("Step:", "Test Step "))):
                    self.step += 1
                    title = re.sub(
                        r"^(?:Step:|Test Step \d+:)\s*", "", line.strip(),
                    )
                    line = (
                        f"{'=' * 18} 【STEP {self.step}】 "
                        f"Test Step {self.step}: {title} {'=' * 18}"
                    )
                if level == "STDOUT":
                    if line.startswith("[LIN exchange]"):
                        if "request=" in line:
                            line = line.replace(
                                "[LIN exchange]", "【SEND】 UDS", 1,
                            )
                        elif "response=" in line:
                            line = line.replace(
                                "[LIN exchange]", "【RECV】 UDS", 1,
                            )
                    elif line.startswith("Expected UDS:"):
                        line = line.replace(
                            "Expected UDS:", "【EXPECT】 UDS:", 1,
                        )
                if level == "STDOUT" and line.startswith("[Step Result]"):
                    self.step_results.append(line)
                if line.startswith("[Step Result]"):
                    line = line.replace(
                        "[Step Result]", "【RESULT】", 1,
                    )
                self.stream.write(
                    f"[{stamp}] [{level}] [{self.phase}] {line}\n",
                )
            self.stream.flush()

    def finish(self):
        """Summarize every reported phase and close the file.

        Args: None.
        Returns: None; incomplete execution is never labelled PASS.
        Author: Kawhi.He.
        """
        failed = any(report.failed for report in self.reports)
        skipped = any(report.skipped for report in self.reports)
        complete = {report.when for report in self.reports} == {
            "setup", "call", "teardown",
        }
        status = "FAIL" if failed else (
            "SKIP" if skipped else "PASS" if complete else "INCOMPLETE"
        )
        self.write("INFO", "RESULT SUMMARY")
        for report in self.reports:
            self.write(
                "INFO", f"{report.when}: {report.outcome.upper()}; "
                f"duration_s={report.duration:.3f}",
            )
        for result in self.step_results:
            self.write("INFO", result)
        if self.first_failure is not None:
            self.write("ERROR", f"First failure: {self.first_failure}")
        self.write("INFO", f"Status {self.case_id}: {status}")
        self.write(
            "INFO",
            f"TEST END; Duration: {perf_counter() - self.started:.3f} s",
        )
        self.stream.close()


class _CaseHandler(logging.Handler):
    """Copy Python logging events to a case transcript. Author: Kawhi.He."""

    def __init__(self, transcript):
        super().__init__(logging.INFO)
        self.transcript = transcript
        self.setFormatter(logging.Formatter("%(name)s: %(message)s"))

    def emit(self, record):
        message = record.getMessage()
        verbose = (
            record.levelno < logging.WARNING
            and record.name == "GenaraApi.GeneralMethods"
            and message.startswith((
                "LIN TX ", "LIN RX ",
                "LIN diagnostic TX ", "LIN diagnostic RX ",
            ))
        )
        if verbose:
            return
        self.transcript.write(
            record.levelname, self.format(record), created=record.created,
        )


class _Tee:
    """Tee complete Python lines without changing pytest's output contents.

    Args:
        original: Current stdout/stderr, including pytest capture proxies.
        transcript: Destination transcript.
        label: STDOUT or STDERR.
    Returns: A stream proxy; incomplete final lines are saved on flush.
    Author: Kawhi.He.
    """

    def __init__(self, original, transcript, label):
        self.original = original
        self.transcript = transcript
        self.label = label
        self.pending = ""

    def write(self, text):
        result = self.original.write(text)
        self.pending += text
        while "\n" in self.pending:
            line, self.pending = self.pending.split("\n", 1)
            self.transcript.write(self.label, line)
        return result

    def flush(self):
        if self.pending:
            self.transcript.write(self.label, self.pending)
            self.pending = ""
        # capsys/capfd can close their proxy during fixture teardown.
        if not getattr(self.original, "closed", False):
            self.original.flush()

    def __getattr__(self, name):
        return getattr(self.original, name)


def pytest_addoption(parser):
    """Register the transcript directory option.

    Args: parser: Pytest argument parser.
    Returns: None. Relative paths resolve against pytest rootpath.
    Author: Kawhi.He.
    """
    parser.addoption(
        "--case-log-dir", default="log", help="Per-case UTF-8 log directory",
    )


@pytest.hookimpl(hookwrapper=True, tryfirst=True)
# pylint: disable-next=unused-argument
def pytest_runtest_protocol(item, nextitem):
    """Keep one transcript open across setup, call and teardown.

    Args: item: Current item. nextitem: Next pytest item, or None.
    Returns: The unchanged pytest hook outcome.
    Author: Kawhi.He.
    """
    transcript = CaseTranscript(item)
    item.stash[_STATE] = transcript
    item.user_properties.append(("case_log", str(transcript.path)))
    try:
        yield
    finally:
        transcript.finish()
        # Keep the platform/terminal able to locate the detailed artifact.
        print(f"\n[Case Log] {transcript.path}", flush=True)


@contextmanager
def _phase_output(item, phase):
    """Attach recording inside pytest capture, restoring process state.

    Args: item: Current item. phase: setup, call or teardown.
    Returns: Context manager yielding None without suppressing exceptions.
    Author: Kawhi.He.
    """
    transcript = item.stash.get(_STATE, None)
    if transcript is None:
        yield
        return
    transcript.phase = phase
    transcript.write("INFO", f"Test phase START: {phase}")
    stdout, stderr = sys.stdout, sys.stderr
    out, err = (
        _Tee(stdout, transcript, "STDOUT"), _Tee(stderr, transcript, "STDERR"),
    )
    root = logging.getLogger()
    # Do not lower the global level: that changes third-party/caplog behavior.
    sources = [logging.getLogger(name) for name in (
        "GenaraApi.GeneralMethods", "framework.session",
    )]
    old_levels = [source.level for source in sources]
    for source in sources:
        source.setLevel(logging.INFO)
    root.addHandler(transcript.handler)
    sys.stdout, sys.stderr = out, err
    try:
        yield
    finally:
        out.flush()
        err.flush()
        if not getattr(stdout, "closed", False):
            sys.stdout = stdout
        if not getattr(stderr, "closed", False):
            sys.stderr = stderr
        root.removeHandler(transcript.handler)
        for source, old_level in zip(sources, old_levels):
            source.setLevel(old_level)
        transcript.write("INFO", f"Test phase END: {phase}")


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_setup(item):
    """Record setup output.

    Args: item: Current pytest item.
    Returns: The unchanged hook outcome.
    Author: Kawhi.He.
    """
    with _phase_output(item, "setup"):
        yield


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_call(item):
    """Record body output.

    Args: item: Current pytest item.
    Returns: The unchanged hook outcome.
    Author: Kawhi.He.
    """
    with _phase_output(item, "call"):
        yield


@pytest.hookimpl(hookwrapper=True, trylast=True)
# pylint: disable-next=unused-argument
def pytest_runtest_teardown(item, nextitem):
    """Record cleanup output.

    Args: item: Current item. nextitem: Next pytest item, or None.
    Returns: The unchanged hook outcome.
    Author: Kawhi.He.
    """
    with _phase_output(item, "teardown"):
        yield


@pytest.hookimpl(hookwrapper=True, trylast=True)
def pytest_runtest_makereport(item, call):
    """Summarize phase failures in the single compact case log.

    Args: item: Current item. call: Pytest phase execution information.
    Returns: The original TestReport, unchanged.
    Author: Kawhi.He.
    """
    outcome = yield
    report = outcome.get_result()
    transcript = item.stash.get(_STATE, None)
    if transcript is None:
        return
    transcript.reports.append(report)
    transcript.write(
        "ERROR" if report.failed else "INFO",
        f"Phase result: {report.when}={report.outcome.upper()}; "
        f"duration_s={report.duration:.6f}",
    )
    if call.excinfo is not None:
        reason = f"{call.excinfo.typename}: {call.excinfo.value}"
        if report.failed and transcript.first_failure is None:
            transcript.first_failure = f"{report.when}; {reason}"
        transcript.write(
            "ERROR" if report.failed else "INFO",
            f"Reason: {reason}",
        )
        if report.failed:
            transcript.write(
                "TRACEBACK", str(call.excinfo.getrepr(style="line")),
            )
    elif report.skipped:
        transcript.write("INFO", f"Skip reason: {report.longrepr}")
    # Native/subprocess output and capsys fixtures may bypass Python stream
    # proxies. Keep the report snapshot too, explicitly NOT event-timestamped.
    for name, content in report.sections:
        if (
            name.endswith(report.when) and content
            and "log" not in name.lower()
        ):
            transcript.write(
                "CAPTURE",
                f"{name} (phase-end snapshot; may duplicate live lines)",
            )
            transcript.write("CAPTURE", content)
