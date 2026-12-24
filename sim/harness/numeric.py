"""The one definition of "a finite real number" shared by the harness validators.

GENERIC CORE. Every validator and grader in this package refuses, at its own
boundary, a value that is not a finite real number: a limit, a transition
level, an output code, a manifest's numeric field. Each site keeps its own
error text -- it knows the field and the file it is reading -- but the rule
lives here alone, so changing it (another accepted numeric type, ``inf``
treated apart from ``NaN``) is one edit rather than one per site. Two values
the rule keeps out would otherwise pass silently:

* ``NaN`` makes every comparison false, so a NaN held to a limit reads as
  within it;
* ``bool`` is an ``int`` subclass, so ``True`` would be compared as ``1``.

Only ``int`` and ``float`` count as numbers. Standard library only.
"""

from __future__ import annotations

import math


def is_real_number(value) -> bool:
    """``value`` is an ``int`` or a ``float``, and not a ``bool``.

    ``bool`` subclasses ``int``, so a bare ``isinstance(value, (int, float))``
    would let ``True`` through as ``1``. Split out from :func:`finite_real`
    for the one validator that reports a wrong type and a non-finite number
    differently (``testbench._finite_number``).
    """
    return not isinstance(value, bool) and isinstance(value, (int, float))


def finite_real(value) -> bool:
    """``value`` is a real number (:func:`is_real_number`) that is finite:
    neither ``NaN`` nor ``+/-inf``."""
    return is_real_number(value) and math.isfinite(value)
