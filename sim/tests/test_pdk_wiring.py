"""Hermetic unit tests for this block's SG13G2 wiring of the generic harness:
``sim/pdk.json``, ``harness/pdk.py`` (multi-family libraries, OSDI, the
``.fetched-version`` marker), ``harness/corners.py`` (per-family corner
bundles and their mismatch twins), ``harness/runner.py`` (per-family
``.lib`` lines, unquoted ``pre_osdi``, the ignored-model diagnostic), the
CLI's PDK-input preflight, and the committed capacitor-corner smoke fixture
``sim/smoke-cap-corners`` (its corners, its decks and its limits, without
simulating it).

Everything here runs against fake PDK installs written into a temporary
directory -- no real PDK, no ngspice. The one class that reads the installed
PDK (``TestInstalledPdk``) skips with an explicit reason when it is absent.
"""

from __future__ import annotations

import contextlib
import io
import json
import math
import os
import re
import shutil
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

TESTS_DIR = Path(__file__).resolve().parent
SIM_DIR = TESTS_DIR.parent
for entry in (str(SIM_DIR), str(TESTS_DIR)):
    if entry not in sys.path:
        sys.path.insert(0, entry)

import environment  # noqa: E402
from harness import cli, corners, report, runner, testbench, toolchain  # noqa: E402
from harness import pdk as pdk_mod  # noqa: E402
from harness.corners import Corner, PvtPoint, build_grid, resolve_corners, supply_points  # noqa: E402
from harness.pdk import Pdk, PdkConfigError, PdkNotFound  # noqa: E402
from harness.report import evaluate_checks  # noqa: E402

ENV_VARS = ("PDK_ROOT", "PDK", "SG13G2_PDK_PATH")
PREFIXES = ("mos_", "cap_", "res_")
LIB_NAMES = ("cornerMOSlv.lib", "cornerCAP.lib", "cornerRES.lib")
MODELS = "libs.tech/ngspice/models"
OSDI = ("psp103.osdi", "r3_cmc.osdi")
FRAGMENT = "Vdd vdd 0 {vdd_val}\nVin in 0 {vin}\nR1 vdd out 1k\nR2 out 0 1k\n"
GOOD_OUTPUT = "\nNo. of Data Rows : 1\nm_vout = 8.541152e-01\nm_vdd = 1.200000e+00\n"
IGNORED_MODEL_OUTPUT = (
    "Warning: Model issue on line 233 :\n"
    "  .model xm1:sg13g2_lv_nmos_psp_rf pspnqs103va type=+1 level=103.60 tr=27. ...\n"
    "Unknown model type pspnqs103va - ignored\n\n" + GOOD_OUTPUT
)
CAP_SMOKE = SIM_DIR / "smoke-cap-corners"


def section_names(text: str) -> set[str]:
    """``.LIB`` section names a corner library declares."""
    return set(re.findall(r"^\s*\.lib\s+(\S+)", text, re.IGNORECASE | re.MULTILINE))


def section_body(text: str, name: str) -> str:
    """The body of ``.LIB <name>`` (exact name -- not its ``_mismatch`` twin)."""
    match = re.search(rf"(?is)^\.LIB\s+{name}\s*$(.*?)^\.ENDL\s+{name}\s*$", text, re.MULTILINE)
    return match.group(1) if match else ""


@contextlib.contextmanager
def isolated_env(**overrides):
    """Environment without any PDK selection variable, plus ``overrides``."""
    with mock.patch.dict(os.environ, clear=False):
        for name in ENV_VARS:
            os.environ.pop(name, None)
        os.environ.update(overrides)
        yield


def fake_pdk(path: Path, *, osdi=OSDI) -> Pdk:
    """A ``Pdk`` for a fake variant directory (files need not exist)."""
    return Pdk(
        name="sg13g2", path=path, variant="ihp-sg13g2", source="test",
        model_lib_rel=f"{MODELS}/{LIB_NAMES[0]}", cap_lib_rel=f"{MODELS}/{LIB_NAMES[1]}",
        res_lib_rel=f"{MODELS}/{LIB_NAMES[2]}", osdi_dir_rel="libs.tech/ngspice/osdi",
        osdi=tuple(osdi),
    )


class FakeInstall:
    """A throwaway ``ihp-sg13g2``-shaped install plus its ``sim/`` config."""

    def __init__(self, root: Path, *, osdi=OSDI, cap=True, res=True, version="0.3.0",
                 config_extra=None):
        self.root = root
        self.variant = root / "ihp-sg13g2"
        models = self.variant / MODELS
        models.mkdir(parents=True)
        for name in LIB_NAMES:
            (models / name).write_text("* fake\n.LIB x\n.ENDL x\n")
        if version:
            (self.variant / ".fetched-version").write_text(version + "\n")
        if osdi:
            osdi_dir = self.variant / "libs.tech/ngspice/osdi"
            osdi_dir.mkdir()
            for name in osdi:
                (osdi_dir / name).write_bytes(b"\x7fELF fake")
        self.sim = root / "sim"
        self.sim.mkdir()
        config = {
            "name": "sg13g2",
            "default_variant": "ihp-sg13g2",
            "model_lib": f"{MODELS}/{LIB_NAMES[0]}",
            "osdi_dir": "libs.tech/ngspice/osdi",
            "osdi": list(osdi or ()),
        }
        if cap:
            config["cap_lib"] = f"{MODELS}/{LIB_NAMES[1]}"
        if res:
            config["res_lib"] = f"{MODELS}/{LIB_NAMES[2]}"
        config.update(config_extra or {})
        (self.sim / "pdk.json").write_text(json.dumps(config))

    def pdk(self) -> Pdk:
        return fake_pdk(self.variant, osdi=OSDI)


class TempDirTestCase(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)


def wiring_testbench(directory: Path, **overrides) -> testbench.Testbench:
    fragment = directory / "frag.spice"
    fragment.write_text(FRAGMENT)
    fields = dict(directory=directory, name="wiring", netlist=fragment, params={"vin": 0.6},
                  measure={"vout": "v(out)", "vdd": "v(vdd)"})
    fields.update(overrides)
    return testbench.Testbench(**fields)


class TestCommittedConfig(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((SIM_DIR / "pdk.json").read_text())

    def test_required_keys(self):
        self.assertEqual(self.config["name"], "sg13g2")
        self.assertEqual(self.config["default_variant"], "ihp-sg13g2")
        self.assertEqual(Path(self.config["model_lib"]).name, LIB_NAMES[0])
        self.assertEqual(Path(self.config["cap_lib"]).name, LIB_NAMES[1])
        self.assertEqual(Path(self.config["res_lib"]).name, LIB_NAMES[2])
        self.assertEqual(self.config["osdi_dir"], "libs.tech/ngspice/osdi")
        for key in ("model_lib", "cap_lib", "res_lib"):
            self.assertFalse(self.config[key].startswith("/"), key)

    def test_osdi_names_the_psp103_and_resistor_models(self):
        for name in ("psp103.osdi", "psp103_nqs.osdi", "r3_cmc.osdi"):
            self.assertIn(name, self.config["osdi"])

    def test_every_family_has_a_library_in_the_config(self):
        self.assertEqual(tuple(corners.FAMILY_LIB_KEYS), tuple(corners.FAMILIES))
        for family, key in corners.FAMILY_LIB_KEYS.items():
            with self.subTest(family=family):
                self.assertIn(key, self.config)

    def test_env_var_name_matches_the_sibling_canary(self):
        self.assertEqual(f"{self.config['name'].upper()}_PDK_PATH", "SG13G2_PDK_PATH")

    def test_optional_keys_load_through_the_config_loader(self):
        extra = pdk_mod._extra_config(self.config, SIM_DIR)
        self.assertEqual(extra["cap_lib_rel"], self.config["cap_lib"])
        self.assertEqual(extra["res_lib_rel"], self.config["res_lib"])
        self.assertEqual(extra["osdi_dir_rel"], self.config["osdi_dir"])
        self.assertEqual(extra["osdi"], tuple(self.config["osdi"]))
        self.assertIsNone(extra["design_include_rel"])

    def test_toolchain_pins_are_valid_and_pin_the_pdk_release(self):
        pins = toolchain.load_pins(SIM_DIR)
        self.assertEqual(pins, {"pdk_version": "0.3.0", "ngspice_min_major": 46,
                                "python_min": "3.10"})
        self.assertEqual(toolchain.check("0.3.0", "ngspice-47 : Circuit", "3.12.3", pins), [])
        self.assertEqual([d.tool for d in toolchain.check("0.2.0", "ngspice-47 : Circuit", "3.12.3", pins)],
                         ["pdk"])
        self.assertEqual([d.tool for d in toolchain.check("0.3.0", "ngspice-45 : Circuit", "3.12.3", pins)],
                         ["ngspice"])


class TestCorners(unittest.TestCase):
    def test_every_corner_bundles_one_section_per_family_in_family_order(self):
        for corner in corners.CORNERS.values():
            with self.subTest(corner=corner.name):
                self.assertEqual(len(corner.sections), len(corners.FAMILIES))
                for section, prefix in zip(corner.sections, PREFIXES):
                    self.assertTrue(section.startswith(prefix), section)

    def test_every_base_corner_has_a_mismatch_twin(self):
        self.assertEqual(len(corners.CORNERS), 2 * len(corners._BASE_CORNERS))
        for name, base in corners._BASE_CORNERS.items():
            with self.subTest(corner=name):
                twin = corners.CORNERS[name + corners.MISMATCH_SUFFIX]
                self.assertEqual(twin.sections, tuple(s + "_mismatch" for s in base.sections))
                self.assertFalse(base.mismatch)
                self.assertTrue(twin.mismatch)
                self.assertEqual(twin.name, name + "_mismatch")

    def test_global_corners_skew_every_family_and_specific_ones_do_not(self):
        c = corners.CORNERS
        self.assertEqual(c["tt"].sections, ("mos_tt", "cap_typ", "res_typ"))
        self.assertEqual(c["ff"].sections, ("mos_ff", "cap_bcs", "res_bcs"))
        self.assertEqual(c["ss"].sections, ("mos_ss", "cap_wcs", "res_wcs"))
        self.assertEqual(c["fs"].sections, ("mos_fs", "cap_typ", "res_typ"))
        self.assertEqual(c["sf"].sections, ("mos_sf", "cap_typ", "res_typ"))
        self.assertEqual(c["cap_ff"].sections, ("mos_tt", "cap_bcs", "res_typ"))
        self.assertEqual(c["cap_ss"].sections, ("mos_tt", "cap_wcs", "res_typ"))
        self.assertEqual(c["res_ff"].sections, ("mos_tt", "cap_typ", "res_bcs"))
        self.assertEqual(c["res_ss"].sections, ("mos_tt", "cap_typ", "res_wcs"))
        self.assertEqual(c["tt_mismatch"].sections,
                         ("mos_tt_mismatch", "cap_typ_mismatch", "res_typ_mismatch"))

    def test_corner_sets_reference_registered_corners(self):
        for name, members in corners.CORNER_SETS.items():
            for member in members:
                self.assertIn(member, corners.CORNERS, name)
        self.assertEqual(corners.DEFAULT_CORNER_SET, "mos")
        self.assertEqual(corners.CORNER_SETS["mos"], ("tt", "ff", "ss", "fs", "sf"))
        self.assertEqual(corners.CORNER_SETS["mos_mismatch"],
                         ("tt_mismatch", "ff_mismatch", "ss_mismatch", "fs_mismatch",
                          "sf_mismatch"))
        self.assertEqual(corners.CORNER_SETS["cap"], ("cap_ff", "cap_ss"))
        self.assertEqual(corners.CORNER_SETS["res_mismatch"],
                         ("res_ff_mismatch", "res_ss_mismatch"))

    def test_resolve_and_select(self):
        self.assertEqual([c.name for c in corners.resolve_corners(["cap"])], ["cap_ff", "cap_ss"])
        self.assertEqual(len(corners.resolve_corners(["mos_mismatch"])), 5)
        self.assertTrue(all(c.mismatch for c in corners.resolve_corners(["cap_mismatch"])))
        self.assertEqual(corners.select_corner_names(None, ["tt", "cap"]), ["tt", "cap"])
        with self.assertRaises(corners.CornerSelectionError):
            corners.resolve_corners(["bcs"])
        with self.assertRaises(corners.CornerSelectionError):
            corners.resolve_corners([])

    def test_sabotage_collapses_to_typical_with_mismatch_off(self):
        sabotaged = corners.sabotage(corners.resolve_corners(["mos_mismatch", "cap"]))
        self.assertEqual([c.name for c in sabotaged],
                         ["tt_mismatch", "ff_mismatch", "ss_mismatch", "fs_mismatch",
                          "sf_mismatch", "cap_ff", "cap_ss"])
        for corner in sabotaged:
            self.assertEqual(corner.sections, corners.CORNERS["tt"].sections)
            self.assertFalse(corner.mismatch)
            self.assertIn("SABOTAGED", corner.description)

    def test_register_corner_enforces_one_section_per_family(self):
        with self.assertRaises(ValueError):
            corners.register_corner("x", ("mos_tt",))
        with self.assertRaises(ValueError):
            corners.register_corner("x", ("mos_tt", "cap_typ", "res_typ", "extra"))
        corners.register_corner("typ_test", ("mos_tt", "cap_typ", "res_typ"), sets=("typ_set",))
        try:
            self.assertEqual(corners.CORNER_SETS["typ_set"], ("typ_test",))
            self.assertFalse(corners.CORNERS["typ_test"].mismatch)
        finally:
            del corners.CORNERS["typ_test"]
            del corners.CORNER_SETS["typ_set"]

    def test_corner_id_names_the_mismatch_corner(self):
        point = PvtPoint(corner=corners.CORNERS["tt_mismatch"], temp_c=27.0, vdd=1.2)
        self.assertEqual(point.corner_id, "tt_mismatch_27c_1.20v")
        self.assertEqual(point.as_dict()["corner_sections"],
                         list(corners.CORNERS["tt_mismatch"].sections))


class TestInstalledPdk(unittest.TestCase):
    """Reads the real IHP-Open-PDK install when there is one."""

    def setUp(self):
        try:
            self.pdk = pdk_mod.find_pdk(SIM_DIR)
        except (PdkNotFound, PdkConfigError) as exc:
            self.skipTest(f"{environment.SKIP_PDK} ({type(exc).__name__})")

    def test_every_corner_section_exists_in_its_familys_library(self):
        declared = {family: section_names(self.pdk.lib_for(family).read_text())
                    for family in corners.FAMILIES}
        for corner in corners.CORNERS.values():
            for family, section in zip(corners.FAMILIES, corner.sections):
                with self.subTest(corner=corner.name, family=family):
                    self.assertIn(section, declared[family])

    def test_only_the_mismatch_sections_include_the_mismatch_models(self):
        mos = self.pdk.lib_for("mos").read_text()
        self.assertIn("sg13g2_moslv_mod_mismatch.lib", section_body(mos, "mos_tt_mismatch"))
        self.assertIn("sg13g2_moslv_mismatch.lib", section_body(mos, "mos_tt_mismatch"))
        self.assertNotIn("mismatch", section_body(mos, "mos_tt"))
        self.assertIn("sg13g2_moslv_mod.lib", section_body(mos, "mos_tt"))
        caps = self.pdk.lib_for("cap").read_text()
        self.assertIn("capacitors_mod_mismatch.lib", section_body(caps, "cap_typ_mismatch"))
        self.assertIn("capacitors_mod.lib", section_body(caps, "cap_typ"))
        res = self.pdk.lib_for("res").read_text()
        self.assertIn("resistors_mod_mismatch.lib", section_body(res, "res_typ_mismatch"))
        self.assertIn("resistors_mod.lib", section_body(res, "res_typ"))

    def test_version_comes_from_the_fetched_version_marker(self):
        self.assertEqual(self.pdk.version, "0.3.0")
        self.assertFalse((self.pdk.path / "SOURCES").exists())
        self.assertEqual(self.pdk.missing_osdi(), [])


class TestPdkDiscovery(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.fake = FakeInstall(self.tmp)

    def test_pdk_root_env(self):
        with isolated_env(PDK_ROOT=str(self.fake.root)):
            found = pdk_mod.find_pdk(self.fake.sim)
        self.assertEqual(found.path, self.fake.variant)
        self.assertEqual(found.source, "PDK_ROOT")
        self.assertEqual(found.variant, "ihp-sg13g2")

    def test_direct_env_var_wins_and_names_the_variant_dir(self):
        with isolated_env(PDK_ROOT="/nonexistent", SG13G2_PDK_PATH=str(self.fake.variant)):
            found = pdk_mod.find_pdk(self.fake.sim)
        self.assertEqual(found.source, "SG13G2_PDK_PATH")
        self.assertEqual(found.cap_lib_rel, f"{MODELS}/{LIB_NAMES[1]}")

    def test_invalid_direct_path_is_pdk_not_found(self):
        with isolated_env(SG13G2_PDK_PATH=str(self.tmp)):
            with self.assertRaises(PdkNotFound):
                pdk_mod.find_pdk(self.fake.sim)

    def test_unknown_variant_is_not_found(self):
        config = json.loads((self.fake.sim / "pdk.json").read_text())
        config["default_variant"] = "no-such-variant-zz"
        (self.fake.sim / "pdk.json").write_text(json.dumps(config))
        with isolated_env():
            with self.assertRaises(PdkNotFound) as caught:
                pdk_mod.find_pdk(self.fake.sim)
        self.assertIn("no-such-variant-zz", str(caught.exception))

    def test_missing_required_key_is_a_config_error(self):
        config = json.loads((self.fake.sim / "pdk.json").read_text())
        del config["model_lib"]
        (self.fake.sim / "pdk.json").write_text(json.dumps(config))
        with isolated_env(PDK_ROOT=str(self.fake.root)):
            with self.assertRaises(PdkConfigError):
                pdk_mod.find_pdk(self.fake.sim)

    def test_optional_keys_are_validated(self):
        cases = (
            ({"osdi": "psp103.osdi"}, "array"),
            ({"osdi": ["psp103.osdi", " "]}, "nonblank"),
            ({"osdi_dir": "  "}, "nonblank"),
            ({"cap_lib": 3}, "nonblank"),
        )
        for index, (extra, message) in enumerate(cases):
            with self.subTest(extra=extra):
                fake = FakeInstall(self.tmp / f"case{index}", config_extra=extra, osdi=None)
                with isolated_env(PDK_ROOT=str(fake.root)), \
                        self.assertRaises(PdkConfigError) as caught:
                    pdk_mod.find_pdk(fake.sim)
                self.assertIn(message, str(caught.exception))

    def test_configured_osdi_reaches_the_pdk(self):
        with isolated_env(PDK_ROOT=str(self.fake.root)):
            found = pdk_mod.find_pdk(self.fake.sim)
        self.assertEqual(found.osdi, OSDI)
        self.assertEqual(found.osdi_dir, self.fake.variant / "libs.tech/ngspice/osdi")

    def test_local_config_overrides_the_committed_one(self):
        (self.fake.sim / "pdk.local.json").write_text(
            json.dumps({"res_lib": f"{MODELS}/{LIB_NAMES[1]}"})
        )
        with isolated_env(PDK_ROOT=str(self.fake.root)):
            found = pdk_mod.find_pdk(self.fake.sim)
        self.assertEqual(found.res_lib_rel, f"{MODELS}/{LIB_NAMES[1]}")

    def test_version_markers(self):
        pdk = self.fake.pdk()
        self.assertEqual(pdk.version, "0.3.0")
        # SOURCES wins when present; its whole first line is the revision.
        (self.fake.variant / "SOURCES").write_text("abc123 open_pdks\nmore\n")
        self.assertEqual(pdk.version, "abc123 open_pdks")
        (self.fake.variant / "SOURCES").unlink()
        (self.fake.variant / ".fetched-version").unlink()
        self.assertEqual(pdk.version, "unknown")

    def test_lib_for_resolves_each_family_and_refuses_the_unconfigured(self):
        pdk = self.fake.pdk()
        for family, name in zip(corners.FAMILIES, LIB_NAMES):
            self.assertEqual(pdk.lib_for(family), self.fake.variant / MODELS / name)
        self.assertEqual(pdk.lib_for("mos"), pdk.model_lib)
        with self.assertRaises(PdkConfigError) as caught:
            pdk.lib_for("bjt")
        self.assertIn("unknown device family", str(caught.exception))
        bare = Pdk(name="sg13g2", path=self.fake.variant, variant="ihp-sg13g2", source="test",
                   model_lib_rel=f"{MODELS}/{LIB_NAMES[0]}")
        self.assertIsNone(bare.cap_lib)
        self.assertIsNone(bare.res_lib)
        with self.assertRaises(PdkConfigError) as caught:
            bare.lib_for("cap")
        self.assertIn("cap_lib", str(caught.exception))
        with self.assertRaises(PdkConfigError) as caught:
            bare.lib_for("res")
        self.assertIn("res_lib", str(caught.exception))

    def test_osdi_paths_and_missing(self):
        pdk = self.fake.pdk()
        self.assertEqual([p.name for p in pdk.osdi_paths], list(OSDI))
        self.assertEqual(pdk.osdi_paths[0], self.fake.variant / "libs.tech/ngspice/osdi/psp103.osdi")
        self.assertEqual(pdk.missing_osdi(), [])
        (self.fake.variant / "libs.tech/ngspice/osdi/r3_cmc.osdi").unlink()
        self.assertEqual(pdk.missing_osdi(), ["r3_cmc.osdi"])
        bare = Pdk(name="x", path=self.tmp, variant="v", source="t", model_lib_rel="m")
        self.assertEqual(bare.osdi_paths, ())
        self.assertEqual(bare.missing_osdi(), [])
        self.assertIsNone(bare.osdi_dir)
        orphan = Pdk(name="x", path=self.tmp, variant="v", source="t", model_lib_rel="m",
                     osdi=("a.osdi",))
        with self.assertRaises(PdkConfigError) as caught:
            orphan.osdi_paths
        self.assertIn("osdi_dir", str(caught.exception))

    def test_provenance_lists_osdi(self):
        provenance = self.fake.pdk().provenance()
        self.assertEqual(provenance["osdi"], list(OSDI))
        self.assertEqual(provenance["version"], "0.3.0")
        self.assertEqual(provenance["name"], "sg13g2")
        self.assertEqual(provenance["variant"], "ihp-sg13g2")


class TestComposeDeck(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.fake = FakeInstall(self.tmp)
        self.tb = wiring_testbench(self.tmp)
        self.point = PvtPoint(corner=corners.CORNERS["ss_mismatch"], temp_c=27.0, vdd=1.08)
        self.pdk = self.fake.pdk()

    def _lines(self, pdk=None, point=None, tb=None) -> list[str]:
        return runner.compose_deck(tb or self.tb, pdk or self.pdk, point or self.point).splitlines()

    def test_one_lib_line_per_family_in_family_order(self):
        models = self.fake.variant / MODELS
        self.assertEqual([line for line in self._lines() if line.startswith(".lib ")], [
            f'.lib "{models / LIB_NAMES[0]}" mos_ss_mismatch',
            f'.lib "{models / LIB_NAMES[1]}" cap_wcs_mismatch',
            f'.lib "{models / LIB_NAMES[2]}" res_wcs_mismatch',
        ])

    def test_params_follow_the_libs_and_precede_the_fragment(self):
        lines = self._lines()
        first_lib = next(i for i, line in enumerate(lines) if line.startswith(".lib "))
        vdd = lines.index(".param vdd_val=1.08")
        self.assertLess(first_lib, vdd)
        self.assertLess(vdd, lines.index(f'.include "{self.tb.netlist}"'))
        for expected in (".param vdd_nom=1.2", ".param temp_c=27.0", ".param vin=0.6", ".temp 27.0"):
            self.assertIn(expected, lines)

    def test_pre_osdi_lines_are_unquoted_and_first_in_the_control_block(self):
        lines = self._lines()
        control = lines.index(".control")
        osdi_dir = self.fake.variant / "libs.tech/ngspice/osdi"
        self.assertEqual(lines[control + 1:control + 3],
                         [f"pre_osdi {osdi_dir / OSDI[0]}", f"pre_osdi {osdi_dir / OSDI[1]}"])
        self.assertFalse(any('"' in line for line in lines[control + 1:control + 3]))
        self.assertLess(control + 2, lines.index("  op"))
        self.assertEqual(lines[-5:], ["  let m_vdd = v(vdd)", "  print m_vout", "  print m_vdd",
                                      ".endc", ".end"])

    def test_a_pdk_without_osdi_emits_no_pre_osdi_lines(self):
        lines = self._lines(pdk=fake_pdk(self.fake.variant, osdi=()))
        self.assertTrue(any(line == ".control" for line in lines))
        self.assertFalse(any(line.startswith("pre_osdi") for line in lines))

    def test_a_pdk_without_a_family_library_cannot_compose(self):
        bare = Pdk(name="gf180", path=self.tmp, variant="gf180mcuD", source="t", model_lib_rel="m")
        with self.assertRaises(PdkConfigError) as caught:
            runner.compose_deck(self.tb, bare, self.point)
        self.assertIn("cap_lib", str(caught.exception))

    def test_hand_built_corner_with_wrong_arity_is_refused(self):
        bad = PvtPoint(corner=Corner("bad", ("mos_ss",)), temp_c=27.0, vdd=1.08)
        with self.assertRaises(ValueError) as caught:
            runner.compose_deck(self.tb, self.pdk, bad)
        self.assertIn("one per device family", str(caught.exception))
        self.assertEqual(runner.corner_sections(corners.CORNERS["tt"]),
                         corners.CORNERS["tt"].sections)

    def test_osdi_path_with_whitespace_is_refused(self):
        spaced = Pdk(name="sg13g2", path=Path("/opt/my pdks/ihp-sg13g2"), variant="v", source="t",
                     model_lib_rel="m", cap_lib_rel="c", res_lib_rel="r",
                     osdi_dir_rel="osdi", osdi=("psp103.osdi",))
        with self.assertRaises(ValueError) as caught:
            runner.compose_deck(self.tb, spaced, self.point)
        self.assertIn("whitespace", str(caught.exception))

    def test_reserved_param_collision_is_refused(self):
        bad = wiring_testbench(self.tmp, params={"VDD_VAL": "1.0"})
        with self.assertRaises(ValueError):
            runner.compose_deck(bad, self.pdk, self.point)

    def test_analyses_pass_through_to_the_control_block(self):
        seeded = wiring_testbench(self.tmp, analyses=("setseed 1", "reset", "op"),
                                  measure={"vout": "v(out)"})
        lines = self._lines(tb=seeded)
        op = lines.index("  op")
        self.assertEqual(lines[op - 2:op + 2],
                         ["  setseed 1", "  reset", "  op", "  let m_vout = v(out)"])

    def test_generic_extension_point_still_works(self):
        lines = runner.compose_deck(self.tb, self.pdk, self.point,
                                    num_threads=2, extra_subckts=lambda pdk: [".subckt wrap a b",
                                                                              ".ends"]).splitlines()
        self.assertEqual(lines[lines.index(".subckt wrap a b") + 1], ".ends")
        self.assertIn("set num_threads=2", lines)


class TestCapacitorCornerFixture(TempDirTestCase):
    """``sim/smoke-cap-corners`` without the PDK: the committed manifest
    selects the capacitor-only corners, each deck carries its corner's MIM
    section, and the manifest's own limits tell an ordered grid from a flat
    one. What the installed PDK measures is ``test_smoke.py``'s job."""

    #: Plausible readings for a 7 x 7 um ``cap_cmim``: ``cap_carea`` at 0.9 x,
    #: 1 x and 1.1 x 1.5 fF/um^2 over 49 um^2, plus the 1.12 fF perimeter term
    #: that no corner scales.
    LOW_TYPICAL_HIGH = (67.27e-15, 74.62e-15, 81.97e-15)

    def setUp(self):
        super().setUp()
        self.fake = FakeInstall(self.tmp)
        self.tb = testbench.load(CAP_SMOKE)
        self.corners = resolve_corners(self.tb.corners)

    def _failures(self, values):
        """``(kind, axis)`` of every limit the manifest fails on synthetic
        successful results that carry ``values``, one per corner."""
        points = build_grid(self.corners, self.tb.temperatures_c,
                            supply_points(self.tb.nominal_supply_v, self.tb.supply_tolerance))
        results = [runner.PointResult(point=point, status="ok", measurements={"c": value})
                   for point, value in zip(points, values)]
        analysis = report.analyze_results(self.tb, points, results)
        self.assertTrue(analysis["reconciliation"]["complete"])
        return [(failure["kind"], failure.get("axis")) for failure in analysis["failures"]]

    def test_the_manifest_selects_the_capacitor_only_corners(self):
        self.assertEqual([corner.name for corner in self.corners], ["cap_ff", "tt", "cap_ss"])
        for corner, section in zip(self.corners, ("cap_bcs", "cap_typ", "cap_wcs")):
            with self.subTest(corner=corner.name):
                self.assertEqual(corner.sections, ("mos_tt", section, "res_typ"))

    def test_each_deck_carries_its_corner_section_in_the_cap_library_line(self):
        cap_lib = self.fake.variant / MODELS / LIB_NAMES[1]
        sections = []
        for corner in self.corners:
            deck = runner.compose_deck(self.tb, self.fake.pdk(),
                                       PvtPoint(corner=corner, temp_c=27.0, vdd=1.2))
            lines = [line for line in deck.splitlines() if line.startswith(f'.lib "{cap_lib}" ')]
            self.assertEqual(len(lines), 1, deck)
            sections.append(lines[0].rsplit(" ", 1)[1])
        self.assertEqual(sections, ["cap_bcs", "cap_typ", "cap_wcs"])

    def test_the_manifest_limits_tell_an_ordered_grid_from_a_flat_one(self):
        """An ordered grid passes; three equal readings fail only the
        process-spread limit; a non-positive or implausibly small reading
        fails its own minimum."""
        low, typical, high = self.LOW_TYPICAL_HIGH
        self.assertEqual(self._failures((low, typical, high)), [])
        self.assertEqual(self._failures((typical, typical, typical)),
                         [("min_spread_pct_by_axis", "process")])
        self.assertEqual(self._failures((-low, typical, high)), [("min", None)])
        self.assertEqual(self._failures((low / 100, typical, high)), [("min", None)])


class TestRunPointDiagnostics(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.fake = FakeInstall(self.tmp)
        self.tb = wiring_testbench(self.tmp)
        self.point = PvtPoint(corner=corners.CORNERS["tt"], temp_c=27.0, vdd=1.2)

    def _run(self, output, pdk):
        proc = SimpleNamespace(stdout=output, stderr="", returncode=0)
        with mock.patch.object(runner.subprocess, "run", return_value=proc) as launch:
            result = runner.run_point(self.tb, pdk, self.point, self.tmp / "run")
        launch.assert_called_once()
        self.assertEqual(launch.call_args.args[0][:2], ["ngspice", "-b"])
        return result

    def test_ignored_model_fails_the_point(self):
        result = self._run(IGNORED_MODEL_OUTPUT, self.fake.pdk())
        self.assertEqual(result.status, "failed")
        self.assertIn("OSDI", result.message)
        self.assertIn("Unknown model type pspnqs103va - ignored", result.message)
        self.assertEqual(result.measurements, {"vout": 0.8541152, "vdd": 1.2})

    def test_native_spice_pdk_keeps_the_generic_behaviour(self):
        native = Pdk(name="gf180", path=self.tmp, variant="gf180mcuD", source="t", model_lib_rel="m",
                     cap_lib_rel="c", res_lib_rel="r")
        result = self._run(IGNORED_MODEL_OUTPUT, native)
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.message, "")

    def test_clean_osdi_run_is_ok(self):
        result = self._run(GOOD_OUTPUT, self.fake.pdk())
        self.assertEqual(result.status, "ok")
        self.assertEqual(result.measurements, {"vout": 0.8541152, "vdd": 1.2})

    def test_missing_simulator_raises(self):
        with mock.patch.object(runner.subprocess, "run", side_effect=FileNotFoundError("ngspice")):
            with self.assertRaises(runner.NgspiceMissing):
                runner.run_point(self.tb, self.fake.pdk(), self.point, self.tmp / "run")

    def test_checks_catch_a_dropped_device(self):
        """The smoke manifest's ``vout`` maximum exists for exactly this failure."""
        dropped = runner.PointResult(point=self.point, status="ok",
                                     measurements={"vout": 1.2, "vdd": 1.2})
        checks = {"vout": {"min": 0.2, "max": 1.1}, "vdd": {"min": 1.19, "max": 1.21}}
        self.assertEqual([(f["measurement"], f["kind"]) for f in evaluate_checks(checks, [dropped], {})],
                         [("vout", "max")])
        conducting = runner.PointResult(point=self.point, status="ok",
                                        measurements={"vout": 0.85, "vdd": 1.2})
        self.assertEqual(evaluate_checks(checks, [conducting], {}), [])

    def test_checks_refuse_a_non_finite_value_or_limit(self):
        """NaN compares False against every limit, i.e. it would read as a pass."""
        good = runner.PointResult(point=self.point, status="ok", measurements={"vout": 0.85})
        for bad in (math.nan, math.inf, -math.inf, True, "0.5"):
            measured = runner.PointResult(point=self.point, status="ok", measurements={"vout": bad})
            with self.subTest(measurement=bad):
                failures = evaluate_checks({"vout": {"min": 0.2, "max": 1.1}}, [measured], {})
                self.assertEqual([(f["measurement"], f["kind"], f["value"]) for f in failures],
                                 [("vout", "min/max", bad)])
                self.assertIn("nonfinite", failures[0]["note"])
            with self.subTest(limit=bad):
                failures = evaluate_checks({"vout": {"min": bad}}, [good], {})
                self.assertEqual([(f["measurement"], f["kind"]) for f in failures],
                                 [("vout", "min/max")])
                self.assertIn("nonfinite", failures[0]["note"])
            with self.subTest(spread=bad):
                failures = evaluate_checks({"vout": {"max_spread_pct": 5.0}}, [good],
                                           {"vout": {"spread_pct": bad}})
                self.assertEqual([(f["measurement"], f["kind"]) for f in failures],
                                 [("vout", "max_spread_pct")])
                self.assertIn("nonfinite", failures[0]["note"])
        self.assertEqual(evaluate_checks({"vout": {"min": 0.2, "max": 1.1}}, [good], {}), [])


class TestManifestNumericFields(TempDirTestCase):
    """A numeric manifest field that is not a finite real number is refused at
    load, naming the field and the offending value."""

    def _load(self, raw_value: str) -> testbench.Testbench:
        experiment = self.tmp / "experiment"
        (experiment / "testbench").mkdir(parents=True, exist_ok=True)
        (experiment / "testbench" / "tb.json").write_text(
            '{"name": "x", "netlist": "x.spice", "measure": {"vout": "v(out)"},\n'
            ' "analyses": ["op"], "nominal_supply_v": ' + raw_value + ',\n'
            ' "evidence": {"record_kind": "characterization", "data_provenance": "unit test"}}\n'
        )
        (experiment / "testbench" / "x.spice").write_text("V1 a 0 1\nR1 a 0 1\n")
        return testbench.load(experiment)

    def test_a_value_that_is_not_a_number_is_reported_with_its_type(self):
        for raw, described in (("true", "bool True"), ("false", "bool False"),
                               ('"1.2"', "str '1.2'"), ("null", "NoneType None"),
                               ("[1.2]", "list [1.2]")):
            with self.subTest(value=raw), self.assertRaises(ValueError) as caught:
                self._load(raw)
            self.assertIn(f"'nominal_supply_v' must be a finite number, got {described}",
                          str(caught.exception))

    def test_a_number_that_overflows_to_infinity_is_reported_by_value(self):
        """``1e999`` is a JSON number, not the ``Infinity`` constant: it decodes
        to ``inf`` and is refused by the numeric check, without a type name."""
        for raw, value in (("1e999", "inf"), ("-1e999", "-inf")):
            with self.subTest(value=raw), self.assertRaises(ValueError) as caught:
                self._load(raw)
            self.assertTrue(str(caught.exception).endswith(
                f"'nominal_supply_v' must be a finite number, got {value}"
            ), str(caught.exception))

    def test_a_finite_number_loads_as_a_float(self):
        for raw, expected in (("1.8", 1.8), ("2", 2.0), ("2e0", 2.0)):
            with self.subTest(value=raw):
                supply = self._load(raw).nominal_supply_v
            self.assertIsInstance(supply, float)
            self.assertEqual(supply, expected)


class TestCliPreflight(TempDirTestCase):
    def setUp(self):
        super().setUp()
        self.fake = FakeInstall(self.tmp)

    def _stderr(self, pdk):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            ok = cli._pdk_inputs_ok(pdk)
        return ok, err.getvalue()

    def test_complete_pdk_passes(self):
        ok, text = self._stderr(self.fake.pdk())
        self.assertTrue(ok)
        self.assertEqual(text, "")

    def test_missing_osdi_is_refused_by_name(self):
        (self.fake.variant / "libs.tech/ngspice/osdi/r3_cmc.osdi").unlink()
        ok, text = self._stderr(self.fake.pdk())
        self.assertFalse(ok)
        self.assertIn("r3_cmc.osdi", text)
        self.assertIn("OSDI", text)

    def test_missing_family_library_is_refused_by_name(self):
        (self.fake.variant / MODELS / LIB_NAMES[1]).unlink()
        ok, text = self._stderr(self.fake.pdk())
        self.assertFalse(ok)
        self.assertIn("cap corner library", text)
        self.assertIn(LIB_NAMES[1], text)

    def test_unconfigured_family_is_refused(self):
        bare = Pdk(name="sg13g2", path=self.fake.variant, variant="ihp-sg13g2", source="t",
                   model_lib_rel=f"{MODELS}/{LIB_NAMES[0]}")
        ok, text = self._stderr(bare)
        self.assertFalse(ok)
        self.assertIn("cap_lib", text)
        self.assertIn("res_lib", text)

    def test_run_stops_before_any_simulator_launch(self):
        (self.fake.variant / "libs.tech/ngspice/osdi/psp103.osdi").unlink()
        experiment = self.tmp / "experiment"
        (experiment / "testbench").mkdir(parents=True)
        (experiment / "testbench" / "tb.json").write_text(json.dumps({
            "name": "x", "netlist": "x.spice", "measure": {"vout": "v(out)"},
            "analyses": ["op"],
            "evidence": {"record_kind": "characterization", "data_provenance": "unit test"},
        }))
        (experiment / "testbench" / "x.spice").write_text("V1 a 0 1\nR1 a 0 1\n")
        out, err = io.StringIO(), io.StringIO()
        with isolated_env(SG13G2_PDK_PATH=str(self.fake.variant)), \
                mock.patch.object(runner.subprocess, "run") as launch, \
                contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = cli.main(["run", str(experiment), "--no-write", "--workdir", str(self.tmp / "w")])
        self.assertEqual(code, 1)
        launch.assert_not_called()
        self.assertNotIn("scratch workspace", out.getvalue())
        self.assertIn("psp103.osdi", err.getvalue())
        self.assertFalse((self.tmp / "w").exists())


if __name__ == "__main__":
    unittest.main()
