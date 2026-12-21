# Roadmap

`sg13g2-sar-adc` is an open-source canary block: a 10-bit fully differential
charge-redistribution SAR ADC on the IHP SG13G2 open PDK (`sg13_lv`, 1.2 V),
designed and verified by AI agents through klayout-tools (`klt`) and the
open-source flow ([`README.md`](README.md), [`CLAUDE.md`](CLAUDE.md)). The
deliverable it is driving toward is **T1 (sim-validated)**: all 11 checklist
items graded met by `klt signoff --manifest signoff/block-manifest.json`, for
both the analog and the digital partition, against a ratified target
specification (#4, [`signoff/block-manifest.json`](signoff/block-manifest.json)).
Its second job is the canary's: every klayout-tools gap met on the way is filed
against the tool, described generically ([`CLAUDE.md`](CLAUDE.md)).

Status as of 2026-12-21, `main` @ `0994c45`. This file orders the work; it is
not evidence and it sets no bound. The evidence of record is
[`signoff/block-manifest.json`](signoff/block-manifest.json) and the recorded
results under `sim/` and `verification/`; the bounds are the target table in
[`README.md`](README.md) until `spec/` holds the ratified specification.
`WORK_PLAN.md` is a generated snapshot of the tracker, not direction.

## Where it stands

- **Design stage: `spec`. Area: not yet measured**
  ([`README.md`](README.md) status fence). No analog schematic is drawn
  ([`design/`](design/README.md)) and nothing is physically implemented: the
  tree holds no synthesized netlist, routed design or layout. Nothing is taped
  out or measured. The one design source on `main` is the first-cut SAR
  controller RTL listed below.
- **The target specification is still DRAFT on `main`.** The eight-row table in
  [`README.md`](README.md) is marked DRAFT and [`spec/`](spec/README.md) is
  empty. Pull request #5 proposes the specification and its decision record; it
  is reviewed and approved as a change but not ratified (see Now).
- **No T1 item is met.** The manifest's `evidence` map is empty on purpose, so
  the grader reports every item unmet; that is the honest record
  ([`signoff/block-manifest.json`](signoff/block-manifest.json)).
- **Done and on `main`:**
  - The signoff manifest, the CI workflow (stdlib-only syntax, unit tests and
    repo hygiene; no PDK, no `klt`) and the hygiene checker (#2,
    [`.github/workflows/ci.yml`](.github/workflows/ci.yml)).
  - The simulation harness extended for SG13G2: PDK and toolchain pins, process
    and mismatch corners, the FFT and DNL/INL graders, a config-driven limits
    check, and a one-device PDK wiring smoke that is not a design netlist
    (#3, #10, [`sim/README.md`](sim/README.md)).
  - A first-cut SAR controller, `rtl/sar_ctrl.v`, with an ideal comparator
    model and a cocotb + Icarus regression against a Python reference model
    ([`rtl/README.md`](rtl/README.md), [`verification/README.md`](verification/README.md)).
    No result from it has been recorded as evidence.
- **Not started:** schematics ([`design/`](design/README.md)), the
  place-and-route request and its power block ([`flow/`](flow/README.md)),
  layout, DRC, LVS, extraction, and every analog bench of the ADC itself.

## Now

- **Ratify the target specification (#1, pull request #5).** The route is in
  [`CLAUDE.md`](CLAUDE.md): an EE review and a market review by distinct
  non-author reviewers against the pull request's head, then operator
  ratification with `2am/ratification` green, then merge of that head. A new
  push restarts the reviews.

What is confirmed to wait on ratification:

- **The limits file.** By design there is none until issue #1 ratifies the
  bounds, and the graders carry no specification value of their own
  ([`sim/README.md`](sim/README.md) §Graders and limits).
- **Any verdict graded against the bounds.** T1 item 5 requires the spec table
  itself to be ratified; a verdict against a draft row is provisional by
  construction
  ([T1 checklist](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md)).
- **The controller's clocking and the final `partition_boundary`** (see Next).
- **The content of [`spec/`](spec/README.md)**, empty until issue #1 closes.

Whether exploratory work may start before ratification, meaning schematics and
bench development against the DRAFT rows, is **not decided**. That is open
direction question 1, and nothing in this file answers it.

## Next

None of these has its own issue yet; the gap-to-T1 tracker (#4) lists the
checklist items they close. They are split by what is known about their
dependence on ratification.

**Confirmed to wait on ratification**, each by the source it cites:

- **Write the limits file from the ratified bounds.** The graders carry no
  specification value until issue #1 ratifies the bounds; then the bounds become
  the limits file ([`sim/README.md`](sim/README.md) §Graders and limits).
- **Settle the controller's cycle allocation against the ratified clock row.**
  The controller on `main` takes N + 3 cycles per back-to-back conversion,
  which [`rtl/README.md`](rtl/README.md) calls "a property of this first cut,
  not a decision"; pull request #5 proposes a different clocking, so the RTL and
  its regression follow whatever is ratified.
- **Rewrite `partition_boundary`** in the manifest with the instantiated cells,
  nets and boundary crossings. The manifest keeps it provisional until the
  target specification is ratified and the schematic and RTL exist
  ([`signoff/block-manifest.json`](signoff/block-manifest.json)).

**Start awaiting a decision** (open direction question 1). The tracker marks
items 1, 5 and 6 as blocked on #1, and the operator has not yet said whether
the work itself may begin against the DRAFT rows and be re-graded once the
bounds are ratified. Plan these as pending that answer, not as deferred.
Either way, any result they produce is graded only against the ratified
bounds:

- **Bring the block's benches into the harness**: coherent-FFT dynamic
  characterization, static ramp / code-density DNL/INL, and capacitor-mismatch
  Monte Carlo ([`CLAUDE.md`](CLAUDE.md) §Harness bootstrap). The Monte Carlo
  runner that records seeds and the number of draws is still future work
  ([`sim/README.md`](sim/README.md) §Corners and Monte Carlo). T1 items 5, 6, 9.
- **Draw the analog signal path** under `design/`: the capacitive DAC, the
  bootstrapped sampling switches and the dynamic latched comparator
  ([`README.md`](README.md), [`rtl/README.md`](rtl/README.md)). T1 item 1,
  analog partition; moves the stage to `schematic-sim` once simulated evidence
  is recorded.

## Later

In the order of the stage ladder in [`README.md`](README.md)
(`spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon`).
Items 1, 2, 5, 7 and 11 need their own evidence for each partition, cited
under the keys `<item>.analog` and `<item>.digital`
([`signoff/block-manifest.json`](signoff/block-manifest.json)). Where the two
partitions need different evidence, both are named below as the
[T1 checklist](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md)
defines them:

- **Full PVT corner verification and Monte Carlo evidence against the ratified
  rows** (T1 items 5 and 6). Analog: corner-matrix simulation of every spec
  row. Digital: multi-corner static timing analysis, setup and hold, plus the
  bit-exact functional suite.
- **Digital synthesis and place-and-route with a real power delivery
  network.** Synthesis produces the gate-level netlist (T1 item 1, digital) and
  place-and-route the routed layout (T1 item 2, digital). Power delivery
  (T1 item 11, digital) is gated on the three reads in
  [`flow/README.md`](flow/README.md): `power.pdn`,
  `power_connectivity.status` in gate-level LVS, and a `klt erc` supply read.
  Those three reads say nothing about the analog partition.
- **Layout, DRC clean and LVS clean through `klt`** (T1 items 2, 3, 4); the
  measured area then replaces "not yet measured".
- **Analog power delivery, with the layout verification above** (T1 item 11,
  analog; manifest key `11.analog`). Two parts, both required. First, a
  `klt erc` supply read over the analog layout that declares every supply as
  `"kind": "supply"`, covers the layers the supplies are routed on and their
  well and substrate ties, and reports one electrical island per supply.
  Second, the analog partition's passing LVS comparison against a reference
  that carries the supply nets, with every declared supply paired to its
  reference-side net in the report's `net_correspondence`. The LVS part is
  item 4's own report, so it cannot be met while that comparison is
  mismatched.
- **Post-layout verification** (T1 item 7). Digital: the functional suite
  re-run on the post-route gate-level netlist with back-annotated SDF timing.
  Analog: for a mixed-signal block the
  [T1 checklist](https://github.com/2AMLogic/klayout-tools/blob/main/docs/design-evidence-tiers.md)
  reads this claim with the digital partition in place. It is the analog spec
  suite re-run on parasitics extracted with the routed controller placed,
  while the controller switches, closing the dynamic FFT rows as
  [`CLAUDE.md`](CLAUDE.md) requires. A `klt pex` of the analog cell alone
  does not make that claim, even beside a passing SDF-annotated digital run:
  neither run exercises the coupling of the controller's switching into the
  analog partition.
  - **This milestone depends on a tool capability that does not exist yet.**
    No `klt` verb produces that evidence today. `klt pex` runs one cell's
    testbench unchanged on the schematic leg and the extracted leg, so
    nothing can be added to the extracted leg alone and nothing crosses the
    boundary to a neighbouring cell
    ([`klt signoff` reference](https://github.com/2AMLogic/klayout-tools/blob/main/docs/cli/signoff.md),
    "Item 7: a declared gap records the claim it cannot make").
  - **Until one does, declare the gap and leave the item unmet.** The
    manifest cites the analog-only `klt pex` report and declares the
    shortfall beside it as a gap row under `spec_rows."7"` (the key
    `"7.analog"` scopes the row to the analog partition), naming the open
    klayout-tools issue that would close it. `klt signoff` then keeps item 7
    `unmet` with reason `partial_coverage`. The declaration records the
    missing claim and never satisfies it, so **T1 stays open** until the
    suite has passed with the routed controller placed and switching.
- **Characterization report** (T1 item 8): per-row performance across
  conditions, and for the digital partition Fmax, area and power across the
  corner set, not only functional pass or fail. Then the **cold-start
  attestation** (T1 item 9) and the item 10 attestation produced by
  `klt signoff --attest 10`.

## Blocked and waiting

| What | Blocker |
|---|---|
| #1, pull request #5 (target specification) | The EE review, the market review and operator ratification are outstanding at the pull request's head; no `2am/ratification` status exists yet (#9). |
| #4 (gap-to-T1 tracker) | Rests blocked until all 11 items pass. Its table marks items 1 to 8 and 11 as blocked on #1. Grading against the bounds is the confirmed part of that (see Now); whether work toward those items may start before ratification is open direction question 1. |
| The limits file | #1 ([`sim/README.md`](sim/README.md)). |
| `flow/request-par.json` and its `power` block (T1 item 11, digital, gate 1) | No verified tap and endcap masters or strap layers are established for this PDK in the scaffold ([`flow/README.md`](flow/README.md)); pull request #5 proposes the answer. |
| T1 item 7, the analog claim with the controller placed and switching | A klayout-tools capability: no `klt` verb produces that evidence today (see Later). The declared gap keeps item 7 `unmet` / `partial_coverage`, and T1 open, until one does. The gap must name the open tool issue that would close it; raising that issue is the friction protocol's job ([`CLAUDE.md`](CLAUDE.md)). |
| Running `klt signoff` in CI | The workflow says the repository has not chosen a pinned `klt` install, and `layout/toolchain.json` describes its pin as a bootstrap starter ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)). |
| [`measurements/`](measurements/README.md) | Empty until tape-out. |

## Not planned

Only what the repository already rules out:

- **Digital background calibration or decimation filtering.** Foreground trim
  or redundancy is added only if capacitor-mismatch Monte Carlo proves the
  10-bit DNL/INL rows require it ([`README.md`](README.md)).
- **An integrated reference buffer LDO.** The block expects clean `VREF` /
  `VCM` pins with a specified source impedance ([`README.md`](README.md)).
- **Relaxing a ratified row to make a result pass.** A spec change is a new
  decision record under `spec/` ([`CLAUDE.md`](CLAUDE.md)).
- **Stubbing a manifest entry to turn a row green**, or deleting a recorded
  result; evidence is append-only
  ([`signoff/block-manifest.json`](signoff/block-manifest.json), [`CLAUDE.md`](CLAUDE.md)).

## Open direction questions

1. Does all design work wait for #1 to be ratified, or may schematics and
   benches start now against the DRAFT rows and be re-graded once the bounds
   are ratified?
2. Is T1 (sim-validated) the end goal for this block, or is a tape-out
   intended? The stage ladder ends at `silicon` and `measurements/` waits for a
   tape-out, but no tier beyond T1 is tracked.
3. After ratification, which comes first: the analog signal path (schematics
   and benches) or the digital controller's place-and-route and power delivery
   evidence? The tracker blocks both on #1 and orders neither.
4. Which `klt` commit should the repository pin so that the signoff grader can
   run in CI? `layout/toolchain.json` holds a bootstrap starter pin that its own
   comment calls a placeholder.
5. [`flow/README.md`](flow/README.md) gate 1 asks for a named tapcell master,
   and pull request #5 records that the standard-cell library has none. Should
   `flow/README.md` be amended to the tapless form once #5 merges, or is a
   separate decision wanted?
