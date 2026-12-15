---
schema: 1
id: sofa-oszn66nm3qj6ofzi
title: Reconcile duplicate master with no state and no history leaves the duplicate
  unparked
type: chore
created: '2026-12-15T01:16:21Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-aqjq6sfy5akltsqa
attachments: []
---

# Reconcile duplicate master with no state and no history leaves the duplicate unparked

Follow-up from review finding `29673e07` on task `sofa-bac9a95c6f6e04f8025096f5949d4622` (PR #103), merged as-is.

## Observed

With `issues/` holding canonical `sofa-x.md` and a duplicate claimant `aaa-dupe.md` (same front-matter id,
filename sorts before canonical), and neither `sofa-x.state.json` nor `sofa-x.jsonl` history present:
`Tracker.reconcile()` processes `aaa-dupe.md` first; the duplicate branch calls `self._park(iid, path.name)`
while `self.get(iid)` fails on the absent state, so `_park` falls back to `_park_state(iid)` which returns
`unreadable state: sofa-x.state.json` — but the duplicate branch discards that return value. The canonical
`sofa-x.md` is then created and adopted, and `reconcile()` returns the duplicate problem string, yet the canonical
record has no `sofa:needs-inspection` label and no note (verified: `labels: None, notes: None`).

## Expected

A duplicate claimant is parked in the same run regardless of its filename sort order: capture the `_park`
problem return into `problems`, and either defer duplicate parking until after the canonical import or re-check
duplicate claimants after `_create_state`/`_adopt`. The existing test covers only the state-present case.

## Acceptance

- A test with duplicate `aaa-dupe.md`, canonical `sofa-x.md`, no state and no history asserts the canonical
  record carries `sofa:needs-inspection` and a note naming `aaa-dupe.md` after one `reconcile()`.
- No file is deleted; `problems` includes the duplicate report and any park failure.
