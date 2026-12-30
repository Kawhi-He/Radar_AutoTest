"""Keep Kick UDS cases aligned with the approved diagnostic address.

Author: Kawhi.He.
"""

import ast
from pathlib import Path


PROTOCOL_DIR = (
    Path(__file__).resolve().parents[1]
    / "tests"
    / "projects"
    / "kick"
    / "protocol"
)
DIAGNOSTIC_APIS = {
    "exchange",
    "run_steps",
    "enter_customer_mode",
    "enter_fct_mode",
    "read_sn",
    "read_software_version",
    "read_hardware_version",
}


def _diagnostic_test_functions(tree):
    """Yield test functions that call a public UDS diagnostic API.

    Args:
        tree: Parsed Python module for a Kick protocol case.
    Returns:
        Iterator of test function definitions using a diagnostic API.
    Author: Kawhi.He.
    """
    for node in ast.walk(tree):
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        if not node.name.startswith("test"):
            continue
        uses_diagnostic = any(
            isinstance(child, ast.Call)
            and isinstance(child.func, ast.Attribute)
            and child.func.attr in DIAGNOSTIC_APIS
            for child in ast.walk(node)
        )
        if uses_diagnostic:
            yield node


def _assigned_nad_values(function):
    """Collect literal values assigned to a test's NAD variable.

    Args:
        function: Test function AST node.
    Returns:
        List of values assigned to the name ``nad``.
    Author: Kawhi.He.
    """
    values = []
    for node in ast.walk(function):
        if isinstance(node, ast.Assign):
            if any(
                isinstance(target, ast.Name) and target.id == "nad"
                for target in node.targets
            ):
                values.append(
                    node.value.value
                    if isinstance(node.value, ast.Constant) else None
                )
        elif isinstance(node, ast.AnnAssign):
            if isinstance(node.target, ast.Name) and node.target.id == "nad":
                values.append(
                    node.value.value
                    if isinstance(node.value, ast.Constant) else None
                )
    return values


def test_kick_uds_cases_explicitly_use_nad_0x6f():
    """Require an explicit Kick NAD for every discovered diagnostic case.

    Args:
        None.
    Returns:
        None when each Kick UDS test explicitly configures NAD 0x6F.
    Author: Kawhi.He.
    """
    checked = 0
    for case_path in sorted(PROTOCOL_DIR.glob("kick-radar_protocol_*.py")):
        tree = ast.parse(case_path.read_text(encoding="utf-8"))
        for function in _diagnostic_test_functions(tree):
            checked += 1
            assert _assigned_nad_values(function) == [0x6F], (
                f"{case_path.name}::{function.name} must explicitly use "
                "NAD 0x6F"
            )

    assert checked > 0, "No Kick UDS diagnostic cases were discovered"
