# Work Plan

Backlog snapshot from current GitHub label state, maintained by the Guide role.

The body below is a snapshot of GitHub label state as of the last merged docs-maintenance PR — it may lag live labels until the next one merges. The `_Generated:` stamp at the top of the generated region dates the snapshot; `git log -1 -- WORK_PLAN.md` finds the merge that wrote it.

<!-- Maintained automatically by the Guide triage agent. Manual edits are fine but may be overwritten. -->

<!-- guide:plan-body:start -->
_Generated: 2026-12-30T01:12:54Z (snapshot; compare against live labels)_
## Operator Attention: Merge-Risk-Hold Pileup

Judge-approved PRs under a hold (`loom:blocked` or `loom:operator`) — a human merge decision, or the prerequisite shown, is missing.

- **#5**: docs: add the target specification and its first decision record *(held: champion merge-risk hold)*

## Very Important

`loom:very-important` (one counts per workspace); every stage takes these first.

_None._

## Important

`loom:important`; taken before unlabelled work.

- **#43**: Test the sibling comparator at the ADC's operating conditions and decide whether to reuse it
- **#47**: Run the remaining 7 PVT points of the bootstrapped-switch bench

## Ready

Human-approved issues (`loom:issue`) ready for implementation — excluding held (`loom:blocked`/`loom:operator`/`loom:frozen`), `loom:building`, and issues with an open linked PR (native admission `OPEN_PR`; listed under Issues with Open PRs).

- **#47**: Run the remaining 7 PVT points of the bootstrapped-switch bench

## Issues with Open PRs (Not Dispatchable)

`loom:issue` issues an open linked PR already holds — native admission would refuse them (`OPEN_PR`); listed with the PR and its stage, not counted above.

_None._

## In Progress

Issues currently being built (`loom:building`).

- **#1**: Draft and ratify the target spec
- **#50**: Resolve terminal-voltage excesses in the bootstrapped input switch

## PRs Awaiting Review

PRs waiting on Judge (`loom:review-requested`).

_None._

## Approved (Awaiting Merge)

PRs that passed review (`loom:pr`); unmarked PRs are queued for Champion auto-merge, PRs marked `*(held …)*` are not (the hold decides), and PRs marked `*(draft: not queued)*` are drafts the Champion queue skips.

- **#5**: docs: add the target specification and its first decision record — closes #1 *(held: champion merge-risk hold)*

## Proposed

Issues carrying `loom:curated`.

- **#1**: Draft and ratify the target spec *(curated)*
- **#42**: Design the bootstrapped input switch and measure its distortion *(curated)* *(held)*
- **#43**: Test the sibling comparator at the ADC's operating conditions and decide whether to reuse it *(curated)*
- **#47**: Run the remaining 7 PVT points of the bootstrapped-switch bench *(curated)*
- **#50**: Resolve terminal-voltage excesses in the bootstrapped input switch *(curated)*

## Proposed (Architect / Hermit)

- **#38**: Share per-axis spread limit keys between manifest validation and reporting *(hermit)*
- **#45**: Remove unused extension hooks from sim/harness *(hermit)*
- **#49**: Use one gate simulation setup for regression and negative controls *(hermit)*
- **#51**: Share the bootstrapped-switch terminal pair mapping *(hermit)*

## Epics

_None._

## Backlog Balance

| Bucket | Count |
|------|-------|
| Operator merge-risk holds | 1 |
| Very important | 0 |
| Important | 2 |
| Ready (`loom:issue`, net of holds/building/open-linked-PRs) | 1 |
| In Progress (`loom:building`) | 2 |
| Held, no other bucket | 3 |
| PRs awaiting review | 0 |
| Approved PRs awaiting merge | 1 |
| Curated | 5 |
| Architect / Hermit proposals | 4 |
| Active epics | 0 |
<!-- guide:plan-body:end -->
