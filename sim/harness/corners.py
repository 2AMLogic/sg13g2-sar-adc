"""Process / voltage / temperature corner definitions and PVT grid mechanics.

GENERIC CORE:

- The classic five-corner MOS process sweep (``tt``, ``ff``, ``ss``, ``fs``,
  ``sf``) most open PDKs ship a ``.lib`` section for, registered below as the
  default ``CORNER_SETS["mos"]``. ``CORNER_SETS["tt"]`` is the reduced,
  single-corner smoke-test set (not a valid evidence matrix on its own).
- :class:`Corner`, :class:`PvtPoint`, :func:`build_grid`, :func:`supply_points`,
  :func:`resolve_corners` -- the PVT-grid arithmetic itself (a corner ×
  temperature × supply full factorial, in a stable order).
- :func:`select_corner_names` -- which selection a run uses: an explicit
  ``--corners`` override, else the testbench manifest's ``corners``, else
  :data:`DEFAULT_CORNER_SET`. Empty or unknown selections are a
  :class:`CornerSelectionError`, never a silent fallback.
- :func:`sabotage` -- the harness's negative control: forces every corner's
  sections to typical so a corner-runner self-test can prove that switching
  corners actually changes what gets simulated, rather than silently
  simulating typical everywhere no matter what was asked for.

EXTENSION POINT -- corner sections don't generalize across PDKs (a PDK's
``.lib`` section names for "fast", "slow", or a device family other than MOS
are PDK-specific), and *which* additional corners matter is block-specific
(a SAR ADC cares about CDAC capacitor corners; a bandgap cares about
resistor and BJT corners; plenty of blocks need only the five MOS corners
as-is). Two ways to extend:

1. Edit the ``sections`` tuple on the built-in :data:`CORNERS` entries if
   this PDK's model library uses different section names than the
   ``tt``/``ff``/``ss``/``fs``/``sf`` default (most open PDKs use exactly
   these names; if not, this is the one edit new to this PDK).
2. Call :func:`register_corner` (and optionally :func:`register_corner_set`)
   to add block-specific corners on top -- see
   ``gf180-sar-adc/sim/harness/corners.py`` for a worked example that adds
   MiM/MOS-cap-dominated corners for a CDAC-heavy block.

ADAPTED FOR IHP SG13G2 (this block; the gf180-sar-adc reference above and
``2AMLogic/sg13g2-comparator`` on this PDK are the patterns):

- A named corner is a bundle of one ``.LIB`` section per family in
  :data:`FAMILIES`, and the sections live in *separate* library files:
  ``mos_*`` in ``cornerMOSlv.lib``, ``cap_*`` in ``cornerCAP.lib`` and
  ``res_*`` in ``cornerRES.lib`` (:data:`FAMILY_LIB_KEYS` names the
  ``sim/pdk.json`` key holding each file). The global ``ff`` / ``ss`` corners
  skew every family together (the PDK calls the passive extremes "best case"
  ``bcs`` = low C / low sheet, and "worst case" ``wcs`` = high C / high
  sheet); ``fs`` / ``sf`` and the family-specific ``cap_*`` / ``res_*``
  corners leave the other families typical.
- There is no global mismatch switch in SG13G2. Local mismatch is a property
  of the ``.LIB`` section loaded. Every built-in corner has a
  ``<name>_mismatch`` twin (:data:`MISMATCH_SUFFIX`) that enables the
  per-instance models. ``tt_mismatch`` selects ``mos_tt_mismatch``,
  ``cap_typ_mismatch``, and ``res_typ_mismatch`` for local mismatch at
  typical process conditions. Process-variation Monte Carlo uses the PDK's
  separate typical-mean statistical sections: ``mos_tt_stat``,
  ``cap_typ_stat``, and ``res_typ_stat``. Those sections have no built-in
  corner selection.
- ``sabotage`` selects each family's plain typical section, removing
  corner skew and local mismatch for the negative control.
"""

from __future__ import annotations

import itertools
from dataclasses import dataclass, field

# Default PVT axes. A block's own CLAUDE.md / spec should state its PVT
# requirement explicitly; these are reasonable open-PDK defaults to start
# from, not a substitute for that statement.
DEFAULT_TEMPERATURES_C: tuple[float, ...] = (-40.0, 27.0, 125.0)
DEFAULT_SUPPLY_TOLERANCE: float = 0.10  # +/-10 %
DEFAULT_NOMINAL_SUPPLY_V: float = 1.2

#: Device families in the order their ``.lib`` sections are included in the
#: generated deck (see runner.compose_deck). The generic core sweeps only
#: "mos" by default; a block adds families (and per-corner sections for them)
#: as it needs them. MOS first, then passives -- the PDK's own order.
FAMILIES: tuple[str, ...] = ("mos", "cap", "res")

#: The ``sim/pdk.json`` key naming the ``.lib`` file that holds each family's
#: ``.LIB`` sections (resolved by ``pdk.Pdk.lib_for``).
FAMILY_LIB_KEYS: dict[str, str] = {"mos": "model_lib", "cap": "cap_lib", "res": "res_lib"}

#: Suffix SG13G2 puts on the section that additionally ``.include``s the
#: family's per-instance local-mismatch model.
MISMATCH_SUFFIX = "_mismatch"

_MOS, _CAP, _RES = range(len(FAMILIES))


@dataclass(frozen=True)
class Corner:
    """A named process corner: an ordered list of model ``.lib`` sections,
    one per entry in :data:`FAMILIES`."""

    name: str
    sections: tuple[str, ...]
    description: str = ""

    @property
    def mismatch(self) -> bool:
        """Do the sections load the per-instance local-mismatch models?"""
        return all(section.endswith(MISMATCH_SUFFIX) for section in self.sections)


def _bundle(mos: str, cap: str, res: str) -> tuple[str, ...]:
    """One ``.LIB`` section per family, in :data:`FAMILIES` order."""
    return (mos, cap, res)


_TYPICAL = _bundle("mos_tt", "cap_typ", "res_typ")


def _skew(name: str, overrides: dict[int, str], description: str) -> Corner:
    """Typical everywhere except the named family indices."""
    sections = list(_TYPICAL)
    for index, section in overrides.items():
        sections[index] = section
    return Corner(name=name, sections=tuple(sections), description=description)


#: Mismatch off. The classic five MOS corners plus the capacitor- and
#: resistor-dominated corners a CDAC-heavy block needs (the MOS corners leave
#: the passives typical, so without them the MIM-cap and resistor models
#: would never be exercised off-typical).
_BASE_CORNERS: dict[str, Corner] = {
    "tt": Corner("tt", _TYPICAL, "all families typical"),
    "ff": Corner("ff", _bundle("mos_ff", "cap_bcs", "res_bcs"),
                 "all families fast (fast MOS, low C, low sheet)"),
    "ss": Corner("ss", _bundle("mos_ss", "cap_wcs", "res_wcs"),
                 "all families slow (slow MOS, high C, high sheet)"),
    "fs": _skew("fs", {_MOS: "mos_fs"}, "fast NMOS / slow PMOS, passives typical"),
    "sf": _skew("sf", {_MOS: "mos_sf"}, "slow NMOS / fast PMOS, passives typical"),
    "cap_ff": _skew("cap_ff", {_CAP: "cap_bcs"}, "MIM caps low (best case), rest typical"),
    "cap_ss": _skew("cap_ss", {_CAP: "cap_wcs"}, "MIM caps high (worst case), rest typical"),
    "res_ff": _skew("res_ff", {_RES: "res_bcs"}, "resistors low (best case), rest typical"),
    "res_ss": _skew("res_ss", {_RES: "res_wcs"}, "resistors high (worst case), rest typical"),
    # The spec sweeps only MOS process. Global ff/ss above also skew the passives.
    "ff_captyp": _skew("ff_captyp", {_MOS: "mos_ff"}, "fast MOS, passives typical"),
    "ss_captyp": _skew("ss_captyp", {_MOS: "mos_ss"}, "slow MOS, passives typical"),
    # Acquisition checks hold MOS slow while sweeping the MIM process.
    "ss_capbcs": _skew("ss_capbcs", {_MOS: "mos_ss", _CAP: "cap_bcs"}, "slow MOS, low C, typical R"),
    "ss_capwcs": _skew("ss_capwcs", {_MOS: "mos_ss", _CAP: "cap_wcs"}, "slow MOS, high C, typical R"),
}

#: Every mismatch-off corner, plus its ``_mismatch`` twin (same process
#: sections, per-instance mismatch models loaded) for local mismatch studies.
CORNERS: dict[str, Corner] = dict(_BASE_CORNERS)
for _name, _corner in _BASE_CORNERS.items():
    CORNERS[_name + MISMATCH_SUFFIX] = Corner(
        name=_name + MISMATCH_SUFFIX,
        sections=tuple(section + MISMATCH_SUFFIX for section in _corner.sections),
        description=_corner.description + ", mismatch ON",
    )

_SPEC_MOS_CORNERS = ("tt", "ff_captyp", "ss_captyp", "fs", "sf")

CORNER_SETS: dict[str, tuple[str, ...]] = {
    # Minimum bar for a quick smoke run. Not a valid evidence matrix on its own.
    "tt": ("tt",),
    # The five classic MOS corners -- the default.
    "mos": ("tt", "ff", "ss", "fs", "sf"),
    # Passive-dominated corners, alone (combine with --corners tt,mos as needed).
    "cap": ("cap_ff", "cap_ss"),
    "res": ("res_ff", "res_ss"),
    # The same selections with the per-instance mismatch models loaded.
    "mos_mismatch": ("tt_mismatch", "ff_mismatch", "ss_mismatch", "fs_mismatch", "sf_mismatch"),
    "cap_mismatch": ("cap_ff_mismatch", "cap_ss_mismatch"),
    "res_mismatch": ("res_ff_mismatch", "res_ss_mismatch"),
    # spec/target-spec.md corner matrix: 45-point grid and statistical rows.
    "spec_acquisition": ("ss_capbcs", "ss_capwcs"),
    "spec_pvt": _SPEC_MOS_CORNERS,
    "spec_mc": tuple(name + MISMATCH_SUFFIX for name in _SPEC_MOS_CORNERS),
}
DEFAULT_CORNER_SET = "mos"

#: Sets that name a specification matrix. A testbench declaring one is complete
#: only when every bundle of model sections in it ran at every PVT tuple.
SPEC_MATRIX_SETS = ("spec_pvt", "spec_mc")

#: The specification's temperature and supply axes, and the binding point
#: (temperature, supply) of the ``spec_acquisition`` capacitor extremes. These
#: are fixed by ``spec/target-spec.md``, never derived from a testbench.
SPEC_TEMPERATURES_C: tuple[float, ...] = (-40.0, 27.0, 125.0)
SPEC_SUPPLIES_V: tuple[float, ...] = (1.08, 1.20, 1.32)
SPEC_ACQUISITION_POINT: tuple[float, float] = (125.0, 1.08)


def register_corner(
    name: str, sections: tuple[str, ...], description: str = "", *, sets: tuple[str, ...] = ()
) -> None:
    """Extension point: add a block-specific corner (and optionally the
    corner set(s) it belongs to) on top of the generic core.

    ``sections`` must have one entry per :data:`FAMILIES` in order -- add to
    ``FAMILIES`` first if this corner needs a device family the core does not
    already sweep (e.g. a capacitor or resistor family).
    """
    if len(sections) != len(FAMILIES):
        raise ValueError(
            f"corner {name!r}: {len(sections)} section(s) given, "
            f"expected one per family {FAMILIES!r}"
        )
    CORNERS[name] = Corner(name=name, sections=sections, description=description)
    for set_name in sets:
        CORNER_SETS[set_name] = CORNER_SETS.get(set_name, ()) + (name,)


def register_corner_set(name: str, corner_names: tuple[str, ...]) -> None:
    """Extension point: name a group of (already-registered) corners."""
    unknown = [c for c in corner_names if c not in CORNERS]
    if unknown:
        raise KeyError(f"corner set {name!r} references unknown corner(s): {unknown}")
    CORNER_SETS[name] = tuple(corner_names)


class CornerSelectionError(KeyError, ValueError):
    """A corner selection that cannot be resolved: empty, blank, or naming a
    corner / corner set that is not registered.

    Subclasses ``KeyError`` (what :func:`resolve_corners` raised for unknown
    names before) and ``ValueError`` (what manifest validation raises), so
    existing ``except`` clauses keep working. ``str()`` is the plain message,
    not ``KeyError``'s quoted repr, so a CLI can print it as-is.
    """

    def __str__(self) -> str:
        return str(self.args[0]) if self.args else ""


def parse_corner_list(text: str) -> list[str]:
    """Split a comma-separated ``--corners`` value into names.

    Surrounding whitespace is ignored; an empty value or an empty element
    (``""``, ``"mos,"``, ``" , "``) is a :class:`CornerSelectionError` rather
    than silently meaning "the default".
    """
    names = [part.strip() for part in text.split(",")]
    if not any(names):
        raise CornerSelectionError("empty corner selection; name at least one corner or corner set")
    if not all(names):
        raise CornerSelectionError(f"corner selection {text!r} contains an empty name")
    return names


def select_corner_names(
    cli_names: list[str] | tuple[str, ...] | None,
    manifest_names: list[str] | tuple[str, ...] | None,
) -> list[str]:
    """Which corner / corner-set names a run should use.

    Precedence: an explicit CLI selection (``cli_names`` not ``None``) wins;
    otherwise the testbench manifest's ``corners`` selection; otherwise the
    generic :data:`DEFAULT_CORNER_SET`. A selection that is present but
    empty is an error, never a fallback to the next source.
    """
    for source, names in (("--corners", cli_names), ("manifest 'corners'", manifest_names)):
        if names is None:
            continue
        names = list(names)
        if not names:
            raise CornerSelectionError(f"{source}: empty corner selection")
        return names
    return [DEFAULT_CORNER_SET]


def resolve_corners(names: list[str] | tuple[str, ...] | None) -> list[Corner]:
    """Turn a list of corner *or* corner-set names into Corner objects.

    ``None`` means the generic :data:`DEFAULT_CORNER_SET`. An empty list, a
    blank name, or a name that is neither a registered corner nor a
    registered corner set raises :class:`CornerSelectionError`.
    """
    if names is None:
        names = [DEFAULT_CORNER_SET]
    names = list(names)
    if not names:
        raise CornerSelectionError("empty corner selection; name at least one corner or corner set")
    resolved: list[Corner] = []
    seen: set[str] = set()
    for name in names:
        if not isinstance(name, str) or not name.strip():
            raise CornerSelectionError(f"invalid corner name {name!r}")
        expanded = CORNER_SETS.get(name, (name,))
        for corner_name in expanded:
            if corner_name in seen:
                continue
            if corner_name not in CORNERS:
                raise CornerSelectionError(
                    f"unknown corner {corner_name!r}; "
                    f"known corners: {', '.join(sorted(CORNERS))}; "
                    f"known sets: {', '.join(sorted(CORNER_SETS))}"
                )
            seen.add(corner_name)
            resolved.append(CORNERS[corner_name])
    return resolved


def sabotage(corner_list: list[Corner]) -> list[Corner]:
    """Return the same corner *names* with every section forced to typical.

    This is the harness's negative control, not a feature: it reproduces the
    exact silent failure mode a corner sweep is most exposed to -- a runner
    that appears to sweep process corners but actually simulates typical
    everywhere (wrong model include, ignored parameter, wrong section name).
    A self-test should run once normally and once sabotaged; the sabotaged
    run's per-axis sensitivity checks (see report.axis_sensitivity) MUST
    fail. If they pass, corner switching is not taking effect and every
    downstream evidence record is worthless. Force ``--no-write`` whenever
    this is used -- a sabotaged run must never enter the evidence tree.

    On this PDK "typical" also means *mismatch off*: a ``<name>_mismatch``
    corner is sabotaged to the plain typical sections, so a mismatch bench's
    statistical spread collapses along with the process skew.
    """
    typical = CORNERS["tt"].sections
    return [
        Corner(name=corner.name, sections=typical, description=f"SABOTAGED ({corner.description})")
        for corner in corner_list
    ]


def supply_points(
    nominal_v: float = DEFAULT_NOMINAL_SUPPLY_V,
    tolerance: float = DEFAULT_SUPPLY_TOLERANCE,
) -> list[float]:
    """Nominal supply and its +/- tolerance rails, low to high."""
    if tolerance <= 0:
        return [round(nominal_v, 6)]
    return [
        round(nominal_v * (1.0 - tolerance), 6),
        round(nominal_v, 6),
        round(nominal_v * (1.0 + tolerance), 6),
    ]


def _format_supply(vdd: float) -> str:
    """Shortest fixed-point text of ``vdd`` with >= 2 and <= 6 decimals."""
    text = f"{vdd:.6f}".rstrip("0")
    whole, _, frac = text.partition(".")
    return f"{whole}.{frac.ljust(2, '0')}"


class DuplicateArtifactError(ValueError):
    """Two grid points map to the same per-point artifact id."""


def check_unique_artifact_ids(points: "list[PvtPoint]") -> None:
    """Raise :class:`DuplicateArtifactError` if any two points share a
    ``corner_id`` (and so would overwrite each other's deck and log)."""
    seen: dict[str, PvtPoint] = {}
    dupes: list[str] = []
    for point in points:
        cid = point.corner_id
        if cid in seen:
            dupes.append(cid)
        seen[cid] = point
    if dupes:
        raise DuplicateArtifactError(
            "duplicate PVT artifact id(s) in grid: "
            + ", ".join(sorted(set(dupes)))
            + "; remove duplicate corners/temperatures/supplies"
        )


@dataclass(frozen=True)
class PvtPoint:
    """One point in the PVT grid -- exactly one ngspice invocation."""

    corner: Corner
    temp_c: float
    vdd: float
    index: int = field(default=0, compare=False)

    @property
    def corner_id(self) -> str:
        """``<process>_<temp>c_<supply>v`` -- the per-corner log/evidence id.

        The supply keeps at least two decimals (``1.80``) and grows to as many
        as needed (up to 6, matching :func:`supply_points` rounding) so close
        supplies such as 1.801 and 1.804 get distinct ids. Grids whose
        supplies are exact to two decimals (the defaults) keep their
        historical ids.
        """
        return f"{self.corner.name}_{self.temp_c:g}c_{_format_supply(self.vdd)}v"

    def as_dict(self) -> dict:
        return {
            "corner": self.corner.name,
            "corner_sections": list(self.corner.sections),
            "temp_c": self.temp_c,
            "vdd": self.vdd,
            "corner_id": self.corner_id,
        }


def build_grid(
    corners: list[Corner],
    temperatures: list[float] | tuple[float, ...],
    supplies: list[float],
) -> list[PvtPoint]:
    """Full factorial P x V x T grid, in a stable, reproducible order."""
    return [
        PvtPoint(corner=corner, temp_c=float(temp), vdd=float(vdd), index=i)
        for i, (corner, temp, vdd) in enumerate(
            itertools.product(corners, temperatures, supplies)
        )
    ]
