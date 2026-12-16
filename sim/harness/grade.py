"""Grade measured metrics against limits read from config.

BLOCK-SPECIFIC (sg13g2-sar-adc), shared by the measurement graders
(:mod:`dynamic`, :mod:`static`). No threshold lives in code. A caller passes a
``limits`` mapping -- ``{metric: {"min": .., "max": .., "max_abs": ..}}``,
normally loaded from a JSON file with :func:`load_limits` -- so a ratified
specification is a file edit, not a code change, and a limit that is not
ratified yet is simply a file that does not exist yet.

A limit is checked only against a metric that was actually measured: a limit
naming a metric absent from the result is an error (:class:`LimitsError`),
never a silent pass, and a non-finite measured value fails every limit it is
held to.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

from .strict_json import no_duplicate_keys

#: Keys one metric's limit object may carry.
LIMIT_KEYS = ("min", "max", "max_abs")


class LimitsError(ValueError):
    """A limits mapping (or limits file) is malformed or names an unknown metric."""


def _is_finite_number(value) -> bool:
    return (
        not isinstance(value, bool)
        and isinstance(value, (int, float))
        and math.isfinite(value)
    )


def validate_limits(limits, known, source: str = "limits") -> dict:
    """Shape-check a limits mapping against the metric names in ``known``.

    Every limit must name a known metric and give at least one of
    :data:`LIMIT_KEYS` as a finite number; anything else -- an unknown key, an
    empty object, a string, ``NaN`` -- is a :class:`LimitsError` naming
    ``source``, the metric and the field, so a typo cannot silently disable
    a check. Returns a copy.
    """
    known = tuple(known)
    if not isinstance(limits, dict):
        raise LimitsError(
            f"{source}: must be an object mapping metric names to limits, "
            f"got {type(limits).__name__}"
        )
    if not limits:
        raise LimitsError(f"{source}: is empty; an empty set of limits verifies nothing")
    out: dict = {}
    for name, spec in limits.items():
        if name not in known:
            raise LimitsError(
                f"{source}: limit {name!r} names a metric that was not measured; "
                f"known metrics: {', '.join(known)}"
            )
        if not isinstance(spec, dict):
            raise LimitsError(
                f"{source}[{name!r}]: must be an object, got {type(spec).__name__}"
            )
        unknown = sorted(set(spec) - set(LIMIT_KEYS))
        if unknown:
            raise LimitsError(
                f"{source}[{name!r}]: unknown key(s) {', '.join(unknown)}; "
                f"known: {', '.join(LIMIT_KEYS)}"
            )
        if not spec:
            raise LimitsError(
                f"{source}[{name!r}]: is empty; give at least one of {', '.join(LIMIT_KEYS)}"
            )
        for key, value in spec.items():
            if not _is_finite_number(value):
                raise LimitsError(
                    f"{source}[{name!r}][{key!r}]: must be a finite number, got {value!r}"
                )
        if "max_abs" in spec and spec["max_abs"] < 0:
            raise LimitsError(
                f"{source}[{name!r}][\"max_abs\"]: must be >= 0, got {spec['max_abs']!r}"
            )
        out[name] = dict(spec)
    return out


def load_limits(path, known) -> dict:
    """Read and validate a JSON limits file (a key declared twice is refused)."""
    path = Path(path)
    try:
        raw = json.loads(path.read_text(), object_pairs_hook=no_duplicate_keys)
    except ValueError as exc:  # JSONDecodeError and the duplicate-key hook
        raise LimitsError(f"{path}: not a valid limits file: {exc}") from exc
    return validate_limits(raw, known, source=str(path))


def grade(metrics: dict, limits: dict, known=None) -> list[dict]:
    """Check ``metrics`` against ``limits``; return the failures (empty == pass).

    ``known`` defaults to the measured metrics themselves. Each failure is
    ``{"metric", "kind", "limit", "value"}`` with ``kind`` one of
    ``"min"`` / ``"max"`` / ``"max_abs"`` (the limit that was violated) or
    ``"nonfinite"`` (a missing or non-finite value, which no limit can be
    held to -- NaN would make every comparison false, i.e. a silent pass).
    """
    limits = validate_limits(limits, known if known is not None else tuple(metrics))
    failures: list[dict] = []
    for name, spec in limits.items():
        value = metrics.get(name)
        if not _is_finite_number(value):
            failures.append(
                {"metric": name, "kind": "nonfinite", "limit": dict(spec), "value": value}
            )
            continue
        if "min" in spec and value < spec["min"]:
            failures.append(
                {"metric": name, "kind": "min", "limit": spec["min"], "value": value}
            )
        if "max" in spec and value > spec["max"]:
            failures.append(
                {"metric": name, "kind": "max", "limit": spec["max"], "value": value}
            )
        if "max_abs" in spec and abs(value) > spec["max_abs"]:
            failures.append(
                {"metric": name, "kind": "max_abs", "limit": spec["max_abs"], "value": value}
            )
    return failures


def passed(failures: list[dict]) -> bool:
    """True when :func:`grade` returned no failures."""
    return not failures
