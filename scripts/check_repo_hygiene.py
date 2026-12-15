#!/usr/bin/env python3
"""Repo-hygiene guard for sg13g2-sar-adc (T1 item 10, repo hygiene).

Four legs, run over the repository's tracked files (`git ls-files`):

  1. Placeholder markers. No tracked file outside the vendored tooling
     directories (`.loom`, `.claude`, `.codex`, `.agents`) carries an
     unfilled scaffold `FILL:` placeholder (an HTML comment that opens with
     that word). Those directories are Loom / Repo-Skills / Codex installs
     rewritten on every resync, and their own test fixtures carry the marker
     on purpose.

  2. Required files. Git must track `LICENSE` and `README.md`. The README's
     `## Status` section opens with a fenced two-field block, before any prose,
     in exactly this form and order:

         Area (measured, post-layout): <number with units | not yet measured>
         Design stage: <spec | schematic-sim | layout-DRC-LVS-clean |
                        extracted-verified | silicon>

     The keys, their spelling and their order are a catalog-wide grep target
     (canary-scaffold.md, "Required README sections" item 2), so the check
     reads the fence itself and never a loose substring match (the README's
     own explanatory comment mentions both keys). `Design stage` is exactly
     one rung of the five-rung ladder -- never a range, a hedge, prose, or
     tier-grant vocabulary -- and `Area` is the literal `not yet measured`
     until a layout exists, then a measured number with units, never a
     target or an estimate.

  3. JSON. `layout/toolchain.json`, `signoff/*.json` and `flow/*.json` parse
     as JSON with no object key declared twice (the stdlib decoder would
     otherwise silently keep only the last value; sim/harness/strict_json.py
     explains the hazard). `layout/toolchain.json` and
     `signoff/block-manifest.json` must be tracked; the two globs may be
     empty.

  4. Signoff manifest structure. `signoff/block-manifest.json` is well-formed
     input for `klt signoff --manifest`: an object whose `kind` is one of
     analog/digital/mixed-signal, whose optional `evidence` is an object and
     whose optional `partition_boundary` is a valid declaration. The guard
     also requires a nonblank `block` name for the fleet roll-up. CI checks
     these fields without installing `klt`. The grader returns exit 1 for
     malformed input and exit 3 (below T1) for this valid, unbuilt block.

Every problem is reported, then:

  exit 0   every leg passed
  exit 1   at least one problem, or the tracked-file list could not be read

Standard library only; no klt, KLayout, PDK or network needed.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import posixpath
import re
import subprocess
import sys
from pathlib import Path

VENDORED_DIRS = (".loom", ".claude", ".codex", ".agents")
# The `\s*` between the comment opener and the word is also what keeps this
# source file from matching itself: a single space there would make this
# tracked file carry the very placeholder it hunts.
PLACEHOLDER_RE = re.compile(rb"<!--\s*FILL:")

README = "README.md"
STATUS_HEADING = "## Status"
FENCE = "```"
# Each key includes the single space that follows its colon: the fence lines
# are a catalog-wide grep target, so `key:value` is a malformed line too.
AREA_KEY = "Area (measured, post-layout): "
STAGE_KEY = "Design stage: "
DESIGN_STAGE_RUNGS = (
    "spec",
    "schematic-sim",
    "layout-DRC-LVS-clean",
    "extracted-verified",
    "silicon",
)
NOT_MEASURED = "not yet measured"

MANIFEST = "signoff/block-manifest.json"
REQUIRED_JSON = ("layout/toolchain.json", MANIFEST)
JSON_GLOBS = ("signoff/*.json", "flow/*.json")

BLOCK_KINDS = ("analog", "digital", "mixed-signal")
PARTITIONED_KIND = "mixed-signal"
PARTITIONS = ("analog", "digital")


def _no_duplicate_keys(pairs: list[tuple[str, object]]) -> dict:
    """``json.loads`` ``object_pairs_hook`` refusing a repeated object key."""
    obj: dict = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate JSON object key {key!r}")
        obj[key] = value
    return obj


def status_fence_problems(text: str) -> list[str]:
    """Check the README's `## Status` fence; return one message per problem."""
    lines = text.splitlines()
    starts = [i for i, line in enumerate(lines) if line.strip() == STATUS_HEADING]
    if len(starts) != 1:
        return [(f"{README}: expected exactly one '{STATUS_HEADING}' heading, "
                 f"found {len(starts)}")]
    start = starts[0]
    end = next((i for i in range(start + 1, len(lines))
                if lines[i].startswith("## ")), len(lines))
    body = lines[start + 1:end]

    first = next((i for i, line in enumerate(body) if line.strip()), None)
    if first is None or body[first].strip() != FENCE:
        return [(f"{README}: the '{STATUS_HEADING}' section must open with a "
                 f"fenced ({FENCE}) two-field status block, before any prose")]
    fields = []
    for line in body[first + 1:]:
        if line.strip() == FENCE:
            break
        fields.append(line)
    else:
        return [f"{README}: the '{STATUS_HEADING}' status fence is never closed"]
    if (len(fields) != 2 or not fields[0].startswith(AREA_KEY)
            or not fields[1].startswith(STAGE_KEY)):
        return [(f"{README}: the '{STATUS_HEADING}' fence must hold exactly "
                 f"two lines, in this order: '{AREA_KEY} <number with units | "
                 f"{NOT_MEASURED}>' then '{STAGE_KEY} <rung>'")]

    problems = []
    area = fields[0][len(AREA_KEY):].strip()
    if not area:
        problems.append(f"{README}: '{AREA_KEY}' has no value; write the "
                        f"literal '{NOT_MEASURED}' until a layout exists, then "
                        f"the measured number with units")
    elif area != NOT_MEASURED and not area[0].isdigit():
        problems.append(f"{README}: '{AREA_KEY}' must be the literal "
                        f"'{NOT_MEASURED}' or a measured number with units "
                        f"(e.g. 1.059 mm²), never a target or an estimate; "
                        f"got {area!r}")
    stage = fields[1][len(STAGE_KEY):].strip()
    if stage not in DESIGN_STAGE_RUNGS:
        problems.append(f"{README}: '{STAGE_KEY}' must be exactly one rung of "
                        f"the ladder ({' | '.join(DESIGN_STAGE_RUNGS)}), "
                        f"describing what this repo has produced and recorded "
                        f"evidence for; got {stage!r}")
    return problems


def manifest_problems(data: object) -> list[str]:
    """Check manifest structure and the block name used by the fleet roll-up."""
    if not isinstance(data, dict):
        return [(f"{MANIFEST}: top level must be a JSON object, "
                 f"got {type(data).__name__}")]
    problems = []

    block = data.get("block")
    if not isinstance(block, str) or not block.strip():
        problems.append(f"{MANIFEST}: 'block' must be a non-empty string; "
                        f"the klt signoff fleet roll-up identifies this "
                        f"block's row by exactly this value")

    kind = data.get("kind")
    if kind not in BLOCK_KINDS:
        problems.append(f"{MANIFEST}: 'kind' must be one of "
                        f"{', '.join(repr(k) for k in BLOCK_KINDS)} "
                        f"(got {kind!r})")

    evidence = data.get("evidence", {})
    if not isinstance(evidence, dict):
        problems.append(f"{MANIFEST}: 'evidence' must be a JSON object keyed "
                        f"by T1 item id, got {type(evidence).__name__}")

    names = "/".join(repr(p) for p in PARTITIONS)
    boundary = data.get("partition_boundary")
    if boundary is not None:
        if kind != PARTITIONED_KIND:
            problems.append(f"{MANIFEST}: 'partition_boundary' is only "
                            f"meaningful for a {PARTITIONED_KIND!r} block "
                            f"(got kind {kind!r})")
        elif not isinstance(boundary, dict):
            problems.append(f"{MANIFEST}: 'partition_boundary' must be a JSON "
                            f"object keyed by partition name ({names}), got "
                            f"{type(boundary).__name__}")
        elif not boundary:
            problems.append(f"{MANIFEST}: 'partition_boundary' must name at "
                            f"least one partition ({names}), got an empty "
                            f"object")
        else:
            for name, statement in boundary.items():
                if name not in PARTITIONS:
                    problems.append(f"{MANIFEST}: 'partition_boundary' key "
                                    f"{name!r} is not a partition of a "
                                    f"{PARTITIONED_KIND!r} block ({names})")
                elif not isinstance(statement, str) or not statement.strip():
                    problems.append(f"{MANIFEST}: 'partition_boundary.{name}' "
                                    f"must be a non-empty string stating which "
                                    f"nets/pins/cells belong to that side")
    return problems


def matches_glob(rel: str, pattern: str) -> bool:
    """True when the repo-relative `rel` matches a one-directory glob such as
    `signoff/*.json`: `*` never crosses a `/` (unlike bare `fnmatch`)."""
    pattern_dir, name_pattern = posixpath.split(pattern)
    rel_dir, name = posixpath.split(rel)
    return rel_dir == pattern_dir and fnmatch.fnmatchcase(name, name_pattern)


class Checker:
    def __init__(self, root: Path):
        self.root = root
        self.problems: list[str] = []
        self.scanned = 0
        self.json_files: list[str] = []

    def fail(self, msg: str) -> None:
        self.problems.append(msg)

    def read(self, rel: str) -> bytes | None:
        try:
            return (self.root / rel).read_bytes()
        except OSError as e:
            self.fail(f"{rel}: cannot read: {e}")
            return None

    def tracked_files(self) -> list[str] | None:
        try:
            run = subprocess.run(
                ["git", "-C", str(self.root), "ls-files", "-z"],
                capture_output=True, check=False)
        except OSError as e:
            self.fail(f"cannot list tracked files under {self.root}: "
                      f"git is unavailable ({e})")
            return None
        if run.returncode != 0:
            stderr = run.stderr.decode("utf-8", "replace").strip()
            self.fail(f"cannot list tracked files under {self.root} "
                      f"(git ls-files exited {run.returncode}); is it a git "
                      f"checkout? {stderr}".rstrip())
            return None
        names = run.stdout.decode("utf-8", "surrogateescape").split("\0")
        return sorted(name for name in names if name)

    def check_placeholders(self, tracked: list[str]) -> None:
        for rel in tracked:
            if rel.split("/", 1)[0] in VENDORED_DIRS:
                continue
            data = self.read(rel)
            if data is None:
                continue
            self.scanned += 1
            for match in PLACEHOLDER_RE.finditer(data):
                line = data.count(b"\n", 0, match.start()) + 1
                self.fail(f"{rel}:{line}: unfilled scaffold placeholder marker "
                          f"(FILL:); fill it in or delete the placeholder")

    def check_status_fence(self) -> None:
        data = self.read(README)
        if data is not None:
            self.problems.extend(
                status_fence_problems(data.decode("utf-8", "replace")))

    def check_json(self, rel: str) -> None:
        data = self.read(rel)
        if data is None:
            return
        self.json_files.append(rel)
        try:
            value = json.loads(data, object_pairs_hook=_no_duplicate_keys)
        except json.JSONDecodeError as e:
            self.fail(f"{rel}:{e.lineno}:{e.colno}: invalid JSON: {e.msg}")
            return
        except ValueError as e:
            self.fail(f"{rel}: invalid JSON: {e}")
            return
        if rel == MANIFEST:
            self.problems.extend(manifest_problems(value))

    def check_json_files(self, tracked: list[str]) -> None:
        tracked_set = set(tracked)
        for rel in REQUIRED_JSON:
            if rel not in tracked_set:
                self.fail(f"{rel}: not tracked; it is a required JSON file")
        wanted = {rel for rel in tracked
                  if any(matches_glob(rel, glob) for glob in JSON_GLOBS)}
        for rel in sorted(wanted | set(REQUIRED_JSON)):
            self.check_json(rel)

    def run(self) -> None:
        tracked = self.tracked_files()
        if tracked is None:
            return
        self.check_placeholders(tracked)
        for rel in (README, "LICENSE"):
            if rel not in tracked:
                self.fail(f"{rel}: not tracked")
        self.check_status_fence()
        self.check_json_files(tracked)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--root", type=Path,
                    default=Path(__file__).resolve().parents[1],
                    help="repository root (default: this script's repo)")
    args = ap.parse_args(argv)
    checker = Checker(args.root)
    checker.run()
    if checker.problems:
        print(f"repo hygiene: {len(checker.problems)} problem(s) under "
              f"{args.root}:", file=sys.stderr)
        for problem in checker.problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print(f"repo hygiene OK: no unfilled placeholder in {checker.scanned} "
          f"tracked file(s); {README} status fence well-formed; "
          f"{len(checker.json_files)} JSON file(s) parse; "
          f"{MANIFEST} well-formed")
    return 0


if __name__ == "__main__":
    sys.exit(main())
