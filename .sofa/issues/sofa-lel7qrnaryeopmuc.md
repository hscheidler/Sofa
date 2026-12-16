---
schema: 1
id: sofa-lel7qrnaryeopmuc
title: _adopt imports a no-history pair with invalid state rev or status instead of
  parking it
type: chore
created: '2026-12-15T01:16:27Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-53gkpftw6jdqyy72
attachments: []
---

# _adopt imports a no-history pair with invalid state rev or status instead of parking it

Follow-up from review finding `5eb2adba` on task `sofa-bac9a95c6f6e04f8025096f5949d4622` (PR #103), merged as-is.

## Observed

`Tracker._adopt(iid)` (called by `reconcile()` for a master/state pair with no history) reads the state JSON and
writes the `imported` event with `state.get("rev")` without validating it, and never checks `status`. A
hand-mangled/foreign partial state (`rev: null`, `status: "banana"`) is adopted: `reconcile()` returns no
problems and the imported event carries `rev: None` (verified); the invalid state stays on disk for the
controller to trip over.

## Expected

Before adopting a no-history pair, validate the state: `rev` a positive int and `status` one of
`open`/`in_progress`/`closed`. On failure, report a problem and park the record (`sofa:needs-inspection` via
`_park_state`) instead of writing an imported event.

## Acceptance

- A test with a no-history state carrying `rev: null` or an invalid status asserts `reconcile()` reports a
  problem, does not append an `imported` event, labels the record for inspection, and leaves the files in place.
- A valid no-history pair still imports with its positive integer rev.
