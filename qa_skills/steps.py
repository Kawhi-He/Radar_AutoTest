"""Data-driven diagnostic steps; JSON data is never evaluated as code.

Author: Kawhi.He.
"""

from time import perf_counter

from . import asserts
from .asserts import _validate_match
from .diagnostic import _validate, exchange
from .errors import QaSkillError


def run_steps(
    lin_bus: object, steps: list, *, nad: int = 111, timeout_s: float = 3.0,
    allow_state_change: bool = True,
) -> dict:
    """Preflight all steps, then exchange and assert each response in order.

    Args:
        lin_bus: Existing framework LIN fixture.
        steps: Nonempty list of name/request_hex/expect objects,
            optional save_as.
            expect contains mode/value_hex and optional mask_hex/length.
        nad: Shared node address, default 111.
        timeout_s: Separate cooperative budget per exchange, in seconds.
        allow_state_change: Defaults to True; False permits only SID 0x22.
    Returns:
        Dictionary of saved complete UDS bytes. Stops on first failure;
        raises QaSkillError. No rollback, interpolation or automatic retries.
    Author: Kawhi.He.
    """
    prepared = []
    saved_names = set()
    try:
        if not isinstance(steps, list) or not steps:
            raise ValueError("steps must be a nonempty list")
        for step in steps:
            if not isinstance(step, dict) or set(step) - {
                "name", "request_hex", "expect", "save_as"
            }:
                raise ValueError(
                    "step must contain only name/request_hex/expect/save_as"
                )
            name = step["name"]
            if not isinstance(name, str) or not name.strip():
                raise ValueError("step name must be a nonempty string")
            request = bytes.fromhex(step["request_hex"])
            _validate(request, nad, timeout_s, allow_state_change)
            expect = step["expect"]
            if not isinstance(expect, dict) or set(expect) - {
                "mode", "value_hex", "mask_hex", "length"
            }:
                raise ValueError(
                    "expect has unknown fields or is not an object"
                )
            expected = bytes.fromhex(expect["value_hex"])
            mode = expect["mode"]
            mask = (bytes.fromhex(expect["mask_hex"])
                    if "mask_hex" in expect else None)
            length = expect.get("length")
            _validate_match(expected, mode, mask, length)
            save_as = step.get("save_as")
            if save_as is not None:
                if (not isinstance(save_as, str) or not save_as.strip()
                        or save_as in saved_names):
                    raise ValueError(
                        "save_as must be a unique nonempty string"
                    )
                saved_names.add(save_as)
            positive_sid = (request[0] + 0x40) & 0xFF
            wait_for_final_response = (
                bool(expected)
                and expected[0] == positive_sid
            )
            prepared.append((
                name, request, expected, mode, mask, length, save_as,
                wait_for_final_response,
            ))
    except Exception as exc:
        raise QaSkillError("UTA0504/LIN", "validate_steps", str(exc)) from exc

    saved = {}
    for index, entry in enumerate(prepared, 1):
        (name, request, expected, mode, mask, length, save_as,
         wait_for_final_response) = entry
        started = perf_counter()
        response = None
        print(f"Step: {name}")
        print(
            f"Expected UDS: {expected.hex(' ').upper()}; "
            f"mode={mode}; length={length!r}"
        )
        if (len(expected) >= 2 and expected[0] == 0x7F
                and expected[1] != request[0]):
            print(
                "WARNING: expected negative-response SID differs "
                "from request SID; matching literal bytes only, "
                "not proving request rejection"
            )
        try:
            response = exchange(
                lin_bus, request, nad=nad, timeout_s=timeout_s,
                allow_state_change=allow_state_change,
                wait_for_final_response=wait_for_final_response,
            )
            asserts.assert_response(response, expected, mode=mode, mask=mask,
                                    length=length, label=name)
        except Exception as exc:
            actual = (
                response.hex(' ').upper() if response is not None
                else "NO COMPLETE RESPONSE"
            )
            print(
                f"[Step Result] {index}/{len(prepared)} FAIL; {name}; "
                f"request={request.hex(' ').upper()}; "
                f"expected={expected.hex(' ').upper()}; "
                f"actual={actual}; elapsed_s={perf_counter() - started:.3f}"
            )
            if index < len(prepared):
                print(
                    f"[Steps Not Run] {len(prepared) - index}; "
                    "stopped on first failure"
                )
            raise QaSkillError(
                "UTA0504/LIN", "run_steps", f"step={name!r}; {exc}"
            ) from exc
        print(
            f"[Step Result] {index}/{len(prepared)} PASS; {name}; "
            f"elapsed_s={perf_counter() - started:.3f}"
        )
        if save_as is not None:
            saved[save_as] = response
    return saved
