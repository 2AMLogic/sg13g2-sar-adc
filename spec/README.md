# spec

Specification and decision records.

- [`target-spec.md`](target-spec.md) — the target table, its test conditions,
  external models and corner matrix. Partially ratified by `DR-0001` (its
  `Status` column says which rows); a row changes only through a new decision
  record.
- [`decision-records/`](decision-records/) — one decision per record,
  `DR-NNNN-<slug>.md`. Records are append-only: a ratified record is never
  rewritten; a reversal is a new record with `Supersedes: DR-NNNN` and a
  back-pointer in the old one.
- [`dr-0001-support/`](dr-0001-support/) — the reproducible arithmetic
  (`calc.py`) and the PDK model probe (`cmim_mismatch_probe.py`) behind
  `DR-0001`. A decision record states what was decided and why and points
  here for the numbers.
