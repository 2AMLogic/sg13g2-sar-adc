"""Explicit skip reasons and environment probes for the tests that need the
PDK or a simulator (``test_smoke.py``, one case of ``test_pdk_wiring.py``).

A missing PDK, ngspice, OSDI library, iverilog or cocotb makes those tests
*skip* -- never fail, and never silently pass: the reason is an explicit
string from this module, reported through ``unittest.skipTest`` so the skip
count and its cause show up in every run. The hermetic tests import nothing
from here.
"""

from __future__ import annotations

import importlib.util
import shutil
import sys
from pathlib import Path

SIM_DIR = Path(__file__).resolve().parent.parent
REPO_ROOT = SIM_DIR.parent
if str(SIM_DIR) not in sys.path:
    sys.path.insert(0, str(SIM_DIR))

from harness import runner, toolchain  # noqa: E402
from harness.pdk import Pdk, PdkConfigError, PdkNotFound, find_pdk  # noqa: E402

SKIP_PDK = (
    "IHP-Open-PDK variant ihp-sg13g2 is not installed (set PDK_ROOT or "
    "SG13G2_PDK_PATH, see sim/README.md); the PDK-dependent test was skipped"
)
SKIP_NGSPICE = "ngspice is not on PATH; the simulator-dependent test was skipped"
SKIP_NGSPICE_OLD = (
    "{exe} is {version}, older than the pinned floor {floor} (sim/toolchain.json), and "
    "cannot load the PDK's OSDI models; the simulator-dependent test was skipped"
)
SKIP_OSDI = (
    "the installed PDK lacks OSDI model libraries ({missing}); build them under "
    "libs.tech/ngspice/osdi (see sim/README.md); the test was skipped"
)


def analog_environment() -> tuple[Pdk | None, list[str]]:
    """``(pdk, reasons)``: the resolved PDK when every analog dependency is
    present, else ``(None, why not)``.

    An ngspice older than the pinned floor counts as absent: it cannot load
    the PDK's OSDI models (the distro's ngspice-42 fails with ``Library
    ... couldn't be loaded``), so it would only turn a skip into a failure
    that says the same thing less clearly.
    """
    try:
        found = find_pdk(SIM_DIR)
    except (PdkNotFound, PdkConfigError) as exc:
        return None, [f"{SKIP_PDK} ({type(exc).__name__})"]
    reasons: list[str] = []
    exe = shutil.which(runner.NGSPICE)
    if exe is None:
        reasons.append(SKIP_NGSPICE)
    else:
        version = runner.ngspice_version()
        major = toolchain.parse_ngspice_major(version)
        floor = toolchain.load_pins(SIM_DIR).get("ngspice_min_major")
        if major is None or (floor is not None and major < floor):
            reasons.append(SKIP_NGSPICE_OLD.format(exe=exe, version=version, floor=floor))
    missing = found.missing_osdi()
    if missing:
        reasons.append(SKIP_OSDI.format(missing=", ".join(missing)))
    return (None, reasons) if reasons else (found, [])


def load_verification_runner():
    """``verification/run.py`` as a module (it is not on any import path)."""
    spec = importlib.util.spec_from_file_location(
        "verification_run", REPO_ROOT / "verification" / "run.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def digital_environment() -> list[str]:
    """Why the cocotb + Icarus regression cannot run here (empty: it can)."""
    return load_verification_runner().missing_tools()
