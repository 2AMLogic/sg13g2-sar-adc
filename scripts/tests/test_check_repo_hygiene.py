"""Regression tests for scripts/check_repo_hygiene.py.

Each test builds a minimal git repository in a temporary directory and runs
the checker against it. Standard library only.

The placeholder marker the checker hunts is assembled at runtime from two
fragments on purpose: written out in full it would be an unfilled marker in
a tracked file, so the checker would flag its own test suite.
"""

import contextlib
import importlib.util
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "check_repo_hygiene.py"
spec = importlib.util.spec_from_file_location("check_repo_hygiene", SCRIPT)
chk = importlib.util.module_from_spec(spec)
spec.loader.exec_module(chk)

MARKER = "<" + "!-- FILL: wire me up -->"
AREA_LINE = "Area (measured, post-layout): not yet measured"
STAGE_LINE = "Design stage: spec"
NOT_MEASURED = "not yet measured"
FENCE = "```\n" + AREA_LINE + "\n" + STAGE_LINE + "\n```\n"
STAGE_RUNGS = (
    "spec",
    "schematic-sim",
    "layout-DRC-LVS-clean",
    "extracted-verified",
    "silicon",
)

README = """\
# demo-block

A demo block.

## Status

```
Area (measured, post-layout): not yet measured
Design stage: spec
```

**Just opened, specification phase.**

## Repo layout

```
design/
```
"""

LICENSE = "Apache License\n"
MANIFEST = {
    "block": "demo-block",
    "kind": "mixed-signal",
    "partition_boundary": {
        "analog": "the sampled signal path",
        "digital": "the control logic",
    },
    "evidence": {},
}
TOOLCHAIN = {"klt_required_commands": ["drc"]}
REMOVE = object()  # sentinel: drop this key from the manifest under test


class Repo:
    """A throwaway git repository; every file written is staged as tracked."""

    def __init__(self, root):
        self.root = Path(root)
        self.write("README.md", README)
        self.write("LICENSE", LICENSE)
        self.write_json(chk.MANIFEST, MANIFEST)
        self.write_json("layout/toolchain.json", TOOLCHAIN)
        self.write("flow/README.md", "# flow\n")
        self.write("design/README.md", "# design\n")
        self.write("sim/harness/__init__.py", "")
        # Vendored tooling: an unfilled marker there is none of this repo's business.
        self.write(".loom/scripts/lib/x.sh", "#!/bin/sh\n" + MARKER + "\n")
        self.write(".claude/skills/x.md", MARKER + "\n")

    def path(self, rel):
        return self.root / rel

    def write(self, rel, text):
        p = self.path(rel)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")

    def write_json(self, rel, data):
        self.write(rel, json.dumps(data, indent=2) + "\n")

    def remove(self, rel):
        self.path(rel).unlink()

    def git(self, *args):
        env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull,
                   GIT_CONFIG_NOSYSTEM="1")
        return subprocess.run(
            ["git", "-C", str(self.root), *args],
            check=True, capture_output=True, text=True, env=env)

    def stage_all(self):
        """Make the working tree's current content the tracked content."""
        self.git("init", "-q")
        self.git("add", "-A")

    def check(self):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = chk.main(["--root", str(self.root)])
        return rc, out.getvalue() + err.getvalue()


class RepoHygieneTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.repo = Repo(self._tmp.name)
        self.repo.stage_all()

    def check(self):
        return self.repo.check()

    def assertProblem(self, report, *fragments):
        for fragment in fragments:
            self.assertIn(fragment, report)


class CleanTree(RepoHygieneTestCase):
    def test_passes_and_reports_what_it_checked(self):
        rc, report = self.check()
        self.assertEqual(rc, 0, report)
        self.assertIn("repo hygiene OK", report)

    def test_every_design_stage_rung_is_accepted(self):
        for rung in STAGE_RUNGS:
            with self.subTest(rung=rung):
                self.repo.write("README.md", README.replace(STAGE_LINE,
                                                            "Design stage: " + rung))
                rc, report = self.check()
                self.assertEqual(rc, 0, report)

    def test_measured_area_with_units_is_accepted(self):
        for area in ("1.059 mm²", "0.072 mm^2", "72,000 um²"):
            with self.subTest(area=area):
                self.repo.write("README.md", README.replace(
                    "not yet measured", area))
                rc, report = self.check()
                self.assertEqual(rc, 0, report)

    def test_empty_optional_json_directories_are_tolerated(self):
        rc, report = self.check()
        self.assertEqual(rc, 0, report)
        self.assertIn("2 JSON file(s)", report)

    def test_every_extra_json_file_in_the_globs_is_parsed(self):
        self.repo.write_json("signoff/evidence-index.json", {"rows": []})
        self.repo.write_json("flow/request-par.json", {"a": 1})
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 0, report)
        self.assertIn("4 JSON file(s)", report)


class RequiredFiles(RepoHygieneTestCase):
    def test_readme_and_license_must_be_tracked(self):
        for name in ("README.md", "LICENSE"):
            with self.subTest(name=name):
                self.repo.git("rm", "--cached", "--", name)
                rc, report = self.check()
                self.repo.git("add", "--", name)
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, name, "not tracked")


class FillMarkers(RepoHygieneTestCase):
    def test_planted_marker_in_a_tracked_file_fails_and_names_it(self):
        self.repo.write("flow/request-par.json", "{\n" + MARKER + "\n}\n")
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "flow/request-par.json:2", "FILL")

    def test_marker_in_an_untracked_file_is_not_scanned(self):
        self.repo.write("design/notes.md", MARKER + "\n")
        rc, report = self.check()
        self.assertEqual(rc, 0, report)

    def test_vendored_tooling_directories_are_not_scanned(self):
        for vendored in (".loom", ".claude", ".codex", ".agents"):
            with self.subTest(vendored=vendored):
                self.repo.write(vendored + "/docs/x.md", MARKER + "\n")
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 0, report)

    def test_marker_inside_the_hygiene_sources_would_be_caught(self):
        self.repo.write("scripts/check_repo_hygiene.py", MARKER + "\n")
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "scripts/check_repo_hygiene.py:1")

    def test_all_hits_are_reported_not_only_the_first(self):
        self.repo.write("design/a.md", MARKER + "\n")
        self.repo.write("design/b.md", "x\n" + MARKER + "\n")
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "design/a.md:1", "design/b.md:2")


class ReadmeStatusFence(RepoHygieneTestCase):
    def fence(self, area, stage):
        return README.replace(AREA_LINE + "\n" + STAGE_LINE, area + "\n" + stage)

    def test_invalid_design_stage_token_fails_and_lists_the_ladder(self):
        for stage in ("bronze", "spec | schematic-sim",
                      ("spec (aiming at " "silicon)"), "Spec", "",
                      "layout-drc-lvs-clean"):
            with self.subTest(stage=stage):
                self.repo.write("README.md", self.fence(AREA_LINE,
                                                        "Design stage: " + stage))
                rc, report = self.check()
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, "README.md", "Design stage")
                for rung in STAGE_RUNGS:
                    self.assertIn(rung, report)

    def test_missing_status_section_fails(self):
        self.repo.write("README.md", "# demo-block\n\nNothing here.\n")
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "## Status")

    def test_fields_outside_a_fence_fail(self):
        self.repo.write("README.md", README.replace("```\n", ""))
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "fence")

    def test_prose_before_the_fence_fails(self):
        self.repo.write("README.md", README.replace(
            "## Status\n\n```\n",
            "## Status\n\nHonest and current.\n\n```\n"))
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "fence")

    def test_renamed_or_reordered_keys_fail(self):
        for area, stage in (
            ("Area (estimated, post-layout): not yet measured", STAGE_LINE),
            ("Area (measured, post-layout):not yet measured", STAGE_LINE),
            (STAGE_LINE, AREA_LINE),
            (AREA_LINE, ""),
        ):
            with self.subTest(area=area, stage=stage):
                self.repo.write("README.md", self.fence(area, stage))
                rc, report = self.check()
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, "README.md")

    def test_area_must_be_measured_or_a_number_with_units(self):
        for area in ("TBD", "N/A", "~0.07 mm2 (estimated)", "≈0.07 mm²"):
            with self.subTest(area=area):
                self.repo.write("README.md", self.fence(
                    "Area (measured, post-layout): " + area, STAGE_LINE))
                rc, report = self.check()
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, "README.md", "Area (measured, "
                                                      "post-layout)")

    def test_key_without_its_space_is_a_malformed_fence_line(self):
        self.repo.write("README.md", self.fence(
            "Area (measured, post-layout):" + AREA_LINE.split("): ", 1)[1],
            STAGE_LINE))
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "exactly two")

    def test_empty_area_value_fails(self):
        self.repo.write("README.md", self.fence(
            "Area (measured, post-layout): ", STAGE_LINE))
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "has no value", NOT_MEASURED)

    def test_unterminated_fence_fails(self):
        self.repo.write("README.md", "# demo-block\n\n## Status\n\n```\n"
                          + AREA_LINE + "\n" + STAGE_LINE + "\n")
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "never closed")

    def test_extra_lines_inside_the_fence_fail(self):
        self.repo.write("README.md", README.replace(
            STAGE_LINE + "\n", STAGE_LINE + "\nTier: gold\n"))
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "exactly two")

    def test_two_status_sections_fail(self):
        self.repo.write("README.md", README + "\n## Status\n\n" + FENCE)
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "README.md", "exactly one")


class JsonFiles(RepoHygieneTestCase):
    def test_invalid_json_in_a_required_file_fails_with_line_and_column(self):
        self.repo.write("layout/toolchain.json", "{\n  \"a\": 1,\n}\n")
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "layout/toolchain.json:3", "invalid JSON")

    def test_invalid_json_in_globs_fails(self):
        self.repo.write("signoff/evidence-index.json", "[1, 2")
        self.repo.write("flow/request-par.json", "{\"a\": ")
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "signoff/evidence-index.json:1",
                           "flow/request-par.json:1")

    def test_duplicate_key_is_refused(self):
        self.repo.write("flow/request-par.json",
                        '{"util": 0.4, "util": 0.9}\n')
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "flow/request-par.json", "duplicate", "util")

    def test_missing_required_file_fails(self):
        self.repo.remove("layout/toolchain.json")
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "layout/toolchain.json", "not tracked")

    def test_json_in_a_nested_directory_is_outside_the_globs(self):
        self.repo.write("signoff/evidence/x.json", "{not json")
        self.repo.stage_all()
        rc, report = self.check()
        self.assertEqual(rc, 0, report)


class SignoffManifest(RepoHygieneTestCase):
    def manifest(self, **changes):
        data = dict(MANIFEST)
        data.update(changes)
        for key, value in list(data.items()):
            if value is REMOVE:
                del data[key]
        self.repo.write_json(chk.MANIFEST, data)

    def test_no_evidence_is_a_valid_spec_stage_manifest(self):
        self.manifest(evidence={})
        rc, report = self.check()
        self.assertEqual(rc, 0, report)

    def test_cited_evidence_entries_do_not_fail_the_structure_check(self):
        self.manifest(evidence={
            "3": "layout/reports/drc.json",
            "5.analog": {"command": ["klt", "sim", "corners.json"],
                         "cwd": "sim/", "content_hash": "sha256:00"},
        })
        rc, report = self.check()
        self.assertEqual(rc, 0, report)

    def test_kind_must_be_a_block_kind(self):
        for kind in ("mixed", "Mixed-Signal", "", None, 3, REMOVE):
            with self.subTest(kind=kind):
                self.manifest(kind=kind)
                rc, report = self.check()
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, chk.MANIFEST, "kind")
                for name in ("analog", "digital", "mixed-signal"):
                    self.assertIn(name, report)

    def test_block_must_be_a_non_empty_string(self):
        for block in ("", "   ", None, REMOVE):
            with self.subTest(block=block):
                self.manifest(block=block)
                rc, report = self.check()
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, chk.MANIFEST, "block")

    def test_evidence_must_be_an_object(self):
        for evidence in ([], None, "drc.json"):
            with self.subTest(evidence=evidence):
                self.manifest(evidence=evidence)
                rc, report = self.check()
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, chk.MANIFEST, "evidence")

    def test_evidence_map_absent_is_allowed(self):
        self.manifest(evidence=REMOVE)
        rc, report = self.check()
        self.assertEqual(rc, 0, report)

    def test_partition_boundary_rules(self):
        for boundary, kind in (
            ("analog side", "mixed-signal"),
            ({}, "mixed-signal"),
            ({"top": "everything"}, "mixed-signal"),
            ({"analog": " "}, "mixed-signal"),
            ({"analog": ["cells"]}, "mixed-signal"),
            ({"analog": "x"}, "analog"),
        ):
            with self.subTest(boundary=boundary, kind=kind):
                self.manifest(partition_boundary=boundary, kind=kind)
                rc, report = self.check()
                self.assertEqual(rc, 1, report)
                self.assertProblem(report, chk.MANIFEST, "partition_boundary")

    def test_one_sided_partition_boundary_is_a_valid_partial_statement(self):
        self.manifest(partition_boundary={"digital": "the control logic"})
        rc, report = self.check()
        self.assertEqual(rc, 0, report)

    def test_single_kind_manifest_needs_no_boundary(self):
        self.manifest(kind="analog", partition_boundary=REMOVE)
        rc, report = self.check()
        self.assertEqual(rc, 0, report)

    def test_top_level_must_be_an_object(self):
        self.repo.write(chk.MANIFEST, "[]\n")
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, chk.MANIFEST, "JSON object")


class NotAGitCheckout(RepoHygieneTestCase):
    def test_without_a_tracked_file_list_the_check_fails_closed(self):
        shutil.rmtree(self.repo.path(".git"))
        rc, report = self.check()
        self.assertEqual(rc, 1, report)
        self.assertProblem(report, "git")


if __name__ == "__main__":
    unittest.main()
