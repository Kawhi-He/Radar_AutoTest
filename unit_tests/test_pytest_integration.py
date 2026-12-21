from pathlib import Path

pytest_plugins = ["pytester"]


def test_failed_case_does_not_reconnect_and_next_case_runs(pytester):
    framework_root = Path(__file__).resolve().parents[1]
    trace = pytester.path / "trace.txt"
    pytester.makeconftest(
        f"""
import importlib.util
import sys
from pathlib import Path
sys.path.insert(0, {str(framework_root)!r})
spec = importlib.util.spec_from_file_location(
    'real_test_plugin', {str(framework_root / 'conftest.py')!r})
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
TRACE = Path({str(trace)!r})
class FakeDevice:
    def __init__(self, **kwargs): pass
    def log(self, text):
        with TRACE.open('a') as output: output.write(text + '\\n')
    def open(self): self.log('open')
    def init_lin(self, *args, **kwargs): self.log('init')
    def receive_lin(self, *args, **kwargs): self.log('drain'); return []
    def close(self): self.log('close')
plugin.UTA0504 = FakeDevice
pytest_addoption = plugin.pytest_addoption
pytest_configure = plugin.pytest_configure
lab_config = plugin.lab_config
device_session = plugin.device_session
lin_bus = plugin.lin_bus
"""
    )
    pytester.makepyfile(
        test_cases="""
def test_first(lin_bus):
    assert False, 'expected failure'

def test_second(lin_bus):
    assert lin_bus.connected
"""
    )
    pytester.makeini("[pytest]\n")
    lab_option = f"--lab-config={framework_root / 'config.json'}"
    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "test_cases.py", lab_option,
        "-q", "--junitxml=result.xml",
    )
    result.assert_outcomes(passed=1, failed=1)
    assert trace.read_text().splitlines() == [
        "open", "init", "drain", "drain", "drain", "drain", "close",
    ]
    report = (pytester.path / "result.xml").read_text(encoding="utf-8")
    assert all(text in report for text in (
        "test_first", "test_second", "expected failure",
    ))
    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "test_cases.py::test_second",
        lab_option, "-q",
    )
    result.assert_outcomes(passed=1)
    assert trace.read_text().splitlines()[-5:] == [
        "open", "init", "drain", "drain", "close",
    ]
    previous_trace = trace.read_text()
    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "test_cases.py", "--offline",
        lab_option, "-q",
    )
    result.assert_outcomes(skipped=2)
    assert trace.read_text() == previous_trace


def test_removed_options_are_not_registered():
    """Verify the parser exposes only the new execution policy switch.

    Args: None.
    Returns: None; no hardware is opened.
    Author: Kawhi.He.
    """
    import importlib.util

    root = Path(__file__).resolve().parents[1]
    spec = importlib.util.spec_from_file_location(
        "option_plugin", root / "conftest.py",
    )
    plugin = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(plugin)

    class Parser:
        """Record option declarations without using pytest internals.

        Args: None.
        Returns: An option recorder; never opens hardware.
        Author: Kawhi.He.
        """

        def __init__(self):
            """Initialize declarations. Args: None. Returns: None."""
            self.options = {}

        def addoption(self, name, **kwargs):
            """Record an option.

            Args: name/kwargs: Declaration.
            Returns: None.
            Author: Kawhi.He.
            """
            self.options[name] = kwargs

    parser = Parser()
    plugin.pytest_addoption(parser)
    assert parser.options["--offline"]["action"] == "store_true"
    assert "--hardware" not in parser.options
    assert "--allow-lin-state-change" not in parser.options


def test_meter_fixture_is_independent_and_closes_its_serial_session(pytester):
    framework_root = Path(__file__).resolve().parents[1]
    trace = pytester.path / "meter-trace.txt"
    pytester.makeconftest(
        f"""
import importlib.util
import sys
from pathlib import Path
sys.path.insert(0, {str(framework_root)!r})
spec = importlib.util.spec_from_file_location(
    'meter_plugin', {str(framework_root / 'conftest.py')!r})
plugin = importlib.util.module_from_spec(spec)
spec.loader.exec_module(plugin)
TRACE = Path({str(trace)!r})
class FakeMeter:
    def __init__(self, port, **kwargs):
        with TRACE.open('a') as output: output.write('open:' + port + '\\n')
    def close(self):
        with TRACE.open('a') as output: output.write('close\\n')
plugin.read_meter_com_port = lambda: 'COM54'
plugin.ElectricalMeter = FakeMeter
pytest_addoption = plugin.pytest_addoption
pytest_configure = plugin.pytest_configure
lab_config = plugin.lab_config
electrical_meter = plugin.electrical_meter
"""
    )
    pytester.makepyfile(
        test_meter="""
def test_meter_fixture(electrical_meter):
    assert electrical_meter is not None
"""
    )
    pytester.makeini("[pytest]\n")

    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "test_meter.py", "-q"
    )

    result.assert_outcomes(passed=1)
    assert trace.read_text().splitlines() == ["open:COM54", "close"]

    result = pytester.runpytest_subprocess(
        "--confcutdir", str(pytester.path), "test_meter.py", "--offline", "-q"
    )
    result.assert_outcomes(skipped=1)
    assert trace.read_text().splitlines() == ["open:COM54", "close"]
