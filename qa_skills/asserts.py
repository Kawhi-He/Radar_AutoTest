"""Readable assertions for generated LIN tests. Author: Kawhi.He."""

from datetime import datetime, timezone

from .errors import QaSkillError


def _validate_match(expected, mode, mask, length):
    """Validate matching rules without accessing hardware.

    Args: expected: Nonempty bytes; mode: Rule name; mask: Optional mask;
        length: Optional exact response length.
    Returns: None, or raises ValueError.
    Author: Kawhi.He.
    """
    if not isinstance(expected, bytes) or not expected:
        raise ValueError("expected must be nonempty bytes")
    if mode not in ("exact", "prefix", "contains", "masked"):
        raise ValueError("mode must be exact, prefix, contains or masked")
    if length is not None and (type(length) is not int or length < 1):
        raise ValueError("length must be a positive integer or None")
    if mode == "masked":
        if not isinstance(mask, bytes) or len(mask) != len(expected):
            raise ValueError(
                "masked mode requires a mask matching expected length"
            )
        if not any(mask):
            raise ValueError("mask must check at least one bit")
    elif mask is not None:
        raise ValueError("mask is only supported in masked mode")
    if length is not None and (length < len(expected) or (
            mode in ("exact", "masked") and length != len(expected))):
        raise ValueError("length contradicts the expected matching rule")


def assert_response(
    actual: bytes, expected: bytes, *, mode: str = "exact",
    mask: bytes = None, length: int = None, label: str = "UDS response",
) -> None:
    """Match response bytes without interpreting SID, DID or NRC.

    Args:
        actual: Complete UDS response bytes.
        expected: Nonempty expected bytes from the approved requirement.
        mode: exact, prefix, contains, or masked (equal-length bitwise match).
        mask: Required by masked; one bits are compared, zero bits ignored.
        length: Optional exact total response length for any matching mode.
        label: Human-readable assertion description.
    Returns:
        None on success; raises QaSkillError with expected/actual on failure.
    Author: Kawhi.He.
    """
    try:
        _validate_match(expected, mode, mask, length)
        if not isinstance(actual, bytes):
            raise ValueError("actual must be bytes")
        matches = False
        if mode == "exact":
            matches = actual == expected
        elif mode == "prefix":
            matches = actual.startswith(expected)
        elif mode == "contains":
            matches = expected in actual
        elif mode == "masked":
            matches = len(actual) == len(expected) and all(
                (a & m) == (e & m) for a, e, m in zip(actual, expected, mask)
            )
        description = (
            f"{label}; mode={mode}; expected={expected.hex(' ').upper()}; "
            f"actual={actual.hex(' ').upper()}; "
            f"mask={mask!r}; length={length!r}"
        )
        assert_equal(matches and (length is None or len(actual) == length),
                     True, label=description)
    except QaSkillError:
        raise
    except Exception as exc:
        raise QaSkillError("assertion", "assert_response", str(exc)) from exc


def assert_equal(
    actual: object, expected: object, *, label: str = "value",
) -> None:
    """Assert exact equality with expected/actual values and UTC time.

    Args:
        actual: Measured value, normally bytes, an integer, or a string.
        expected: Exact expected value from the approved test requirement.
        label: Human-readable measured quantity, default 'value'.
    Returns:
        None on equality; otherwise raises QaSkillError. A non-code-reading
        engineer can identify what was expected, measured and when it failed.
    Author: Kawhi.He.
    """
    when = datetime.now(timezone.utc).isoformat()
    try:
        if actual == expected:
            print(
                f"[Skill Verify] PASS; {label}; expected={expected!r}; "
                f"actual={actual!r}; when={when}"
            )
            return
    except Exception as exc:
        raise QaSkillError(
            "assertion", "assert_equal",
            f"{label}; comparison failed: {exc}; when={when}",
        ) from exc
    raise QaSkillError(
        "assertion", "assert_equal",
        f"{label}; expected={expected!r}; actual={actual!r}; when={when}",
    )
