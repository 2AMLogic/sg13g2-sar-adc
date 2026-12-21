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

- **Design stage: `spec`. Area: not yet measured.** Nothing is designed, taped
  out or measured ([`README.md`](README.md) status fence).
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
  push restarts the reviews. Everything below waits on this.

## Next

Each of these is named in the repository as the step that follows
ratification. None has its own issue yet; the gap-to-T1 tracker (#4) lists the
checklist items they close.

- **Write the limits file from the ratified bounds.** The graders carry no
  specification value until issue #1 ratifies the bounds; then the bounds become
  the limits file ([`sim/README.md`](sim/README.md) §Graders and limits).
- **Bring the block's benches into the harness**: coherent-FFT dynamic
  characterization, static ramp / code-density DNL/INL, and capacitor-mismatch
  Monte Carlo ([`CLAUDE.md`](CLAUDE.md) §Harness bootstrap). The Monte Carlo
  runner that records seeds and the number of draws is still future work
  ([`sim/README.md`](sim/README.md) §Corners and Monte Carlo). T1 items 5, 6, 9.
- **Draw the analog signal path** under `design/`: the capacitive DAC, the
  bootstrapped sampling switches and the dynamic latched comparator
  ([`README.md`](README.md), [`rtl/README.md`](rtl/README.md)). T1 item 1; moves
  the stage to `schematic-sim` once simulated evidence is recorded.
- **Settle the controller's cycle allocation against the ratified clock row.**
  The controller on `main` takes N + 3 cycles per back-to-back conversion,
  which [`rtl/README.md`](rtl/README.md) calls "a property of this first cut,
  not a decision"; pull request #5 proposes a different clocking, so the RTL and
  its regression follow whatever is ratified.
- **Rewrite `partition_boundary`** in the manifest with the instantiated cells,
  nets and boundary crossings once the schematic and RTL exist
  ([`signoff/block-manifest.json`](signoff/block-manifest.json)).

## Later

In the order of the stage ladder in [`README.md`](README.md)
(`spec | schematic-sim | layout-DRC-LVS-clean | extracted-verified | silicon`):

- **Full PVT corner verification and Monte Carlo evidence against the ratified
  rows** (T1 items 5 and 6).
- **Digital place-and-route with a real power delivery network**, gated on the
  three reads in [`flow/README.md`](flow/README.md): `power.pdn`,
  `power_connectivity.status` in gate-level LVS, and a `klt erc` supply read
  (T1 item 11).
- **Layout, DRC clean and LVS clean through `klt`** (T1 items 2, 3, 4); the
  measured area then replaces "not yet measured".
- **Post-layout RC-extracted verification**, closing the dynamic FFT rows on
  extracted netlists as [`CLAUDE.md`](CLAUDE.md) requires (T1 item 7).
- **Characterization report and cold-start attestation** (T1 items 8, 9), then
  the item 10 attestation produced by `klt signoff --attest 10`.

## Blocked and waiting

| What | Blocker |
|---|---|
| #1, pull request #5 (target specification) | The EE review, the market review and operator ratification are outstanding at the pull request's head; no `2am/ratification` status exists yet (#9). |
| #4, T1 items 1 to 8 and 11 | #1. The tracker rests blocked until all 11 items pass. |
| The limits file | #1 ([`sim/README.md`](sim/README.md)). |
| `flow/request-par.json` and its `power` block (T1 item 11, gate 1) | No verified tap and endcap masters or strap layers are established for this PDK in the scaffold ([`flow/README.md`](flow/README.md)); pull request #5 proposes the answer. |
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
