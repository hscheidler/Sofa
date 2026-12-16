---
schema: 1
id: sofa-ppx5ps5bf56pjmkp
title: 'Progress-aware waste accounting: exclude failed runs with progress from report
  waste'
type: chore
created: '2026-12-15T07:48:06Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Progress-aware waste accounting in sofa report

PR #77 (Progress-aware waste accounting, abandoned) had one remaining change not on main: `report._ledger` counts every failed run as waste even when the ledger records `runs.progress > 0`, i.e. the rerun resumed work instead of restarting from zero. Requirement: "If a step has to be restarted, the previous run counts as waste. If the rerun picks up where the previous run was interrupted, it does not."

## Expected

`report._ledger` reads the `runs.progress` column when present (older ledgers without it still read) and counts failed runs only when `COALESCE(progress, 0) = 0` as waste/failed; failed runs with progress > 0 are resumed and not counted as waste. Add tests for progress=0 counted, progress=1 excluded, and no-progress-column legacy ledger still readable.

## References

Abandoned PR #77 branch `sofa/task-sofa-ce7875cda876c609913812441462918e` had the implementation and tests; most of its report outcome changes already landed on main.
