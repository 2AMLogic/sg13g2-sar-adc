"""Static linearity graders: DNL / INL of an ADC from code transitions.

For DR-0001 use line="best_fit" and input_range=(-VREF, VREF) with analyze_ramp.
The default endpoint reference follows
``2AMLogic/sky130-sar-adc``'s ``sim/cdac-array-transfer/run_mc.py`` and the
``gen_extracted_inl_dnl_tb.py`` bench of ``2AMLogic/gf180-sar-adc``. Standard
library only.

DEFINITIONS (IEEE 1241-style static test). ``M = 2**n_bits`` codes, and
``T[k]`` for ``k = 1 .. M-1`` is the code transition *level*: the input at
which the output code crosses from ``k-1`` to ``k``. An ideal ADC has
``T[k] = k`` LSB.

* DNL of an interior code ``k`` (``1 <= k <= M-2``): the code's actual width
  divided by the actual LSB, minus 1. ``DNL = -1`` is a missing code; below
  -1, a non-monotonic one. The two end codes have only one measured
  transition, so their DNL is undefined (``None``), never 0.
* INL at transition ``k`` (``1 <= k <= M-1``): the departure of ``T[k]`` from
  the reference line, in LSB. Two reference lines, selected by ``line``:

  - ``"endpoint"``: the straight line through the first and last transition
    levels, ``T[1]`` and ``T[M-1]``. Both ends read 0 by construction, and a
    gain or offset error is removed; a bow shows in full.
  - ``"best_fit"``: the least-squares line through all the transition levels.
    It minimises the *squared* residual, so its RMS INL is never larger than
    the endpoint figure; its maximum ``|INL|`` is usually smaller too, but is
    not bounded by it. It is the flattering of the two references -- record
    which one a number came from.

  The actual LSB is the reference line's slope (``(T[M-1] - T[1]) / (M-2)``
  for the endpoint line).

INPUT FORMS. :func:`analyze_ramp` takes measured transition levels directly
(a ramp or servo test; pass ``input_range`` to check reachability of every code);
:func:`analyze_histogram` takes a code-density
histogram (a linear ramp or servo sweep over the full scale, where
``T[k]`` is the cumulative count up to code ``k-1`` divided by the total,
expressed as a fraction of full scale). Both share :func:`linearity`.

LIMITS come from config, never from code: :func:`grade` checks the metrics in
:data:`METRICS` against a ``limits`` mapping (:mod:`grade`). The spec-shaped
figures are ``dnl_abs_max`` and ``inl_abs_max``; the signed ``*_max`` /
``*_min`` say which way the converter errs. The limit's key carries the
comparison, so a strict inequality keeps its excluded endpoint:

* ``|DNL| < 0.75 LSB``  becomes ``{"dnl_abs_max": {"exclusive_max": 0.75}}``
  -- a peak of exactly 0.75 LSB fails;
* ``|DNL| <= 0.75 LSB`` becomes ``{"dnl_abs_max": {"max": 0.75}}`` -- a peak
  of exactly 0.75 LSB passes;
* no missing codes      becomes ``{"missing_code_count": {"max": 0}}`` --
  inclusive, so a count of zero passes.

Fixtures: :func:`ideal_ramp` (the ideal transition characteristic),
:func:`quantize` (an ideal quantizer built from a transition characteristic,
planted defects included) and :func:`histogram_from_codes`.
"""

from __future__ import annotations

from bisect import bisect_right

from .grade import grade as _grade
from .numeric import finite_real

#: Metrics :func:`grade` holds to limits, as returned by the analyzers.
#: ``*_abs_max`` is the spec-shaped figure (``|DNL| < 0.75 LSB`` becomes
#: ``{"dnl_abs_max": {"exclusive_max": 0.75}}``); the signed ones say which
#: way it erred.
METRICS = (
    "dnl_abs_max", "inl_abs_max", "dnl_max", "inl_max", "dnl_min", "inl_min", "missing_code_count",
)

#: Reference lines an INL figure can be referred to (see the module docstring).
LINES = ("endpoint", "best_fit")

#: Largest resolution the graders accept; keeps an accidental huge ``n_bits``
#: from allocating lists it cannot fill.
MAX_N_BITS = 24


def code_count(n_bits: int) -> int:
    """Number of codes of an ``n_bits`` converter."""
    _check_n_bits(n_bits)
    return 2**n_bits


def _check_n_bits(n_bits) -> None:
    if isinstance(n_bits, bool) or not isinstance(n_bits, int) or not 2 <= n_bits <= MAX_N_BITS:
        raise ValueError(f"n_bits must be an integer in 2..{MAX_N_BITS}, got {n_bits!r}")


def _check_line(line: str) -> None:
    if line not in LINES:
        raise ValueError(f"line must be one of {', '.join(LINES)}, got {line!r}")


def ideal_ramp(n_bits: int) -> list[float]:
    """The ideal transition characteristic ``T[k] = k`` (LSB), ``k = 1 .. M-1``."""
    _check_n_bits(n_bits)
    return [float(k) for k in range(1, 2**n_bits)]


def quantize(inputs, transitions, n_bits: int) -> list[int]:
    """Codes an ideal quantizer with the given transition levels produces for
    ``inputs``: the number of transition levels at or below each input. A
    planted defect in ``transitions`` (a missing code is a repeated level)
    propagates straight into the code stream."""
    levels = _check_transitions(transitions, n_bits)
    return [bisect_right(levels, float(value)) for value in inputs]


def histogram_from_codes(codes, n_bits: int) -> list[int]:
    """Code-density histogram: how many times each code ``0 .. M-1`` occurs."""
    count = code_count(n_bits)
    histogram = [0] * count
    for i, code in enumerate(codes):
        if isinstance(code, bool) or not isinstance(code, int) or not 0 <= code < count:
            raise ValueError(
                f"code stream sample {i} is {code!r}, not an integer in 0..{count - 1}"
            )
        histogram[code] += 1
    return histogram


def _check_transitions(transitions, n_bits: int, allow_infinite: bool = False) -> list[float]:
    _check_n_bits(n_bits)
    expected = 2**n_bits - 1
    if isinstance(transitions, (str, bytes)) or not hasattr(transitions, "__len__"):
        raise ValueError("transitions must be a sequence of code transition levels")
    if len(transitions) != expected:
        raise ValueError(
            f"expected {expected} transition levels for {n_bits} bits, got {len(transitions)}"
        )
    levels: list[float] = []
    for k, value in enumerate(transitions, start=1):
        unbounded = allow_infinite and value in (float("-inf"), float("inf"))
        if not (unbounded or finite_real(value)):
            raise ValueError(f"transition level T[{k}] is missing or non-finite ({value!r})")
        levels.append(float(value))
    return levels


def transitions_from_histogram(counts, n_bits: int) -> list[float]:
    """Transition levels from a code-density histogram, as fractions of full scale.

    ``T[k] = sum(counts[0..k-1]) / total`` for ``k = 1 .. M-1``."""
    _check_n_bits(n_bits)
    expected = 2**n_bits
    if isinstance(counts, (str, bytes)) or not hasattr(counts, "__len__"):
        raise ValueError("counts must be a sequence of per-code histogram counts")
    if len(counts) != expected:
        raise ValueError(f"expected {expected} histogram bins for {n_bits} bits, got {len(counts)}")
    values: list[float] = []
    for code, count in enumerate(counts):
        if not finite_real(count):
            raise ValueError(f"histogram count for code {code} is non-finite ({count!r})")
        if count < 0:
            raise ValueError(f"histogram count for code {code} is negative ({count!r})")
        values.append(float(count))
    total = sum(values)
    if total <= 0:
        raise ValueError("the histogram is empty: a code-density record needs at least one hit")
    levels: list[float] = []
    cumulative = 0.0
    for count in values[:-1]:
        cumulative += count
        levels.append(cumulative / total)
    return levels


def _fit_line(levels: list[float]) -> tuple[float, float]:
    """Least-squares ``T[k] ~ intercept + slope * k`` over ``k = 1 .. M-1``."""
    n = len(levels)
    mean_k = (n + 1) / 2.0
    mean_t = sum(levels) / n
    sxx = sum((k - mean_k) ** 2 for k in range(1, n + 1))
    sxy = sum((k - mean_k) * (t - mean_t) for k, t in enumerate(levels, start=1))
    slope = sxy / sxx
    return mean_t - slope * mean_k, slope


def linearity(transitions, n_bits: int, line: str = "endpoint", input_range=None) -> dict:
    """DNL and INL of a converter with the given transition levels.

    ``transitions`` holds ``T[1] .. T[M-1]`` in any consistent input unit
    (volts, or LSB); DNL and INL come out in LSB and ``lsb`` in that unit.
    ``line`` selects the INL reference line (:data:`LINES`). Raises
    ValueError for a malformed characteristic -- a non-positive actual LSB
    makes every LSB-referred figure meaningless -- rather than reporting one.

    With ``input_range`` ``(low, high)``, in the unit of ``transitions``, a
    code is missing if its interval has no positive-width overlap with that
    range. This includes the two rail codes, whose intervals extend to
    infinity. Without a range only non-positive interior widths are checked.

    A transition not strictly inside ``input_range`` is unobservable. A bench
    that found no crossing passes ``-inf`` (below the range) or ``inf``
    (above), never a rail value. ``unobserved_transitions`` lists their ``k``.
    If there is any, the reference line and so every DNL and INL figure is
    ``None``, which :func:`grade` fails; missing codes are still reported.
    """
    levels = _check_transitions(transitions, n_bits, allow_infinite=input_range is not None)
    _check_line(line)
    low, high = float("-inf"), float("inf")
    if input_range is not None:
        low, high = input_range
        if not (finite_real(low) and finite_real(high) and low < high):
            raise ValueError(f"input_range {input_range!r} is not a finite (low, high) pair")
    unobserved: list[int] = []
    if input_range is not None:
        unobserved = [k for k, t in enumerate(levels, start=1) if not low < t < high]

    base = lsb = None
    if not unobserved:
        if line == "endpoint":
            lsb = (levels[-1] - levels[0]) / (len(levels) - 1)
            base = levels[0] - lsb
        else:
            base, lsb = _fit_line(levels)
        # ``base + lsb * k`` is the reference line's value at transition ``k``.
        if not lsb > 0:
            raise ValueError(
                f"the {line} LSB is {lsb!r}: the transition levels do not increase across the "
                "range, so no LSB-referred figure is meaningful"
            )

    count = 2**n_bits
    dnl: list[float | None] = [None] * count
    inl: list[float | None] = [None] * count
    missing: list[int] = []
    non_monotonic = False

    if levels[0] <= low:
        missing.append(0)

    # Code k spans transitions k and k+1: T[k-1] and T[k] in the 0-based list.
    for k in range(1, count - 1):
        lower, upper = levels[k - 1], levels[k]
        width = upper - lower
        if lsb is not None:
            dnl[k] = width / lsb - 1.0
        if min(upper, high) <= max(lower, low):
            missing.append(k)
        non_monotonic = non_monotonic or width < 0
    if levels[-1] >= high:
        missing.append(count - 1)
    if lsb is not None:
        for k in range(1, count):
            inl[k] = (levels[k - 1] - (base + lsb * k)) / lsb
    defined_dnl = [v for v in dnl if v is not None]
    defined_inl = [v for v in inl if v is not None]
    return {
        "n_bits": n_bits,
        "line": line,
        "lsb": lsb,
        "dnl_lsb": dnl,
        "inl_lsb": inl,
        "dnl_max": max(defined_dnl, default=None),
        "dnl_min": min(defined_dnl, default=None),
        "inl_max": max(defined_inl, default=None),
        "inl_min": min(defined_inl, default=None),
        "dnl_abs_max": max((abs(v) for v in defined_dnl), default=None),
        "inl_abs_max": max((abs(v) for v in defined_inl), default=None),
        "unobserved_transitions": unobserved,
        "missing_codes": missing,
        "missing_code_count": len(missing),
        "non_monotonic": non_monotonic,
    }


def analyze_ramp(transitions, n_bits: int, line: str = "endpoint", input_range=None) -> dict:
    """:func:`linearity` on measured transition levels (a ramp / servo test)."""
    return linearity(transitions, n_bits, line, input_range)


def analyze_histogram(counts, n_bits: int, line: str = "endpoint") -> dict:
    """:func:`linearity` on a code-density histogram (see the module docstring).

    ``missing_codes`` is read from every bin, rails included: a code with no
    hits is missing whether or not a transition width exists for it. The
    transition-only path cannot see the end codes, so their DNL stays undefined.
    """
    result = linearity(transitions_from_histogram(counts, n_bits), n_bits, line)
    missing = [code for code, count in enumerate(counts) if count == 0]
    result["missing_codes"] = missing
    result["missing_code_count"] = len(missing)
    return result


def grade(result: dict, limits: dict) -> list[dict]:
    """Check a :func:`linearity` result's :data:`METRICS` against ``limits``
    (``{"dnl_abs_max": {"exclusive_max": ..}, "dnl_max": {"max_abs": ..}, ...}``);
    returns the failures, empty == pass."""
    return _grade({name: result[name] for name in METRICS}, limits, known=METRICS)
