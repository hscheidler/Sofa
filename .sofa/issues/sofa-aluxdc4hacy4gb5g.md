---
schema: 1
id: sofa-aluxdc4hacy4gb5g
title: Collect the runner's test inventory in the same environment as the executed
  suite
type: chore
created: '2026-12-13T09:49:51Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

# Collect the runner's test inventory in the same environment as the executed suite

`impl["test_inventory"]` is full of `unittest.loader._FailedTest` placeholders for modules that are actually
green. Every verify/review round then re-derives coverage by hand and distrusts the inventory.

Retro evidence (recurring): "Inventory lists loader failures. Checks show 572/572 green. Contradiction
unreconcilable without execution." · "the inventory is ~30 unittest.loader._FailedTest artifacts and cannot be
trusted as module presence" · "Inventory collected in the same environment as the suite run ... so the
cross-check costs nothing" · "Pre-change baseline check absent (baseline null). Inventory list inconsistent with
suite result."

Fix: collect the inventory in the same environment as the executed unit suite (`PYTHONPATH=src`,
`top_level_dir='.'`), and if any `_FailedTest` placeholder remains, record why. A module that ran green must
not appear as a loader failure. Acceptance: for a green suite the inventory lists the real case ids with no
`_FailedTest` entries, or an explicit note explaining them.
