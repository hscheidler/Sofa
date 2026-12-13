---
schema: 1
id: sofa-kkbozpdk5i3kjhb3
title: Attach the full changed files and a caller index to the review input
type: chore
created: '2026-12-13T09:49:51Z'
author: sofa
source: null
external_ref: null
links:
- type: duplicates
  target: sofa-k4nhlqzykaayiquv
attachments: []
---

# Attach the full changed files and a caller index to the review input

The dominant retrospective ask: reviewers get only diff hunks and then reason statically about callers and
collaborators. Small turns would be much stronger with the whole changed file plus a one-line index of its key
callers.

Retro evidence: "Attach the current text of controller.ready (controller.py:89-109) and the storage
record/edge shapes to the review packet so contracts can be read directly instead of inferred" · "The full head
text of src/sofa/report.py (or the base file) and a caller index for _ledger/recent_runs" · "Full head sources
of controller.py, runner.py and failure_policy.py alongside the diff" · "The render or caller code that consumes
_ledger's runs dict; it would have let me confirm or dismiss the missing-'failed'-key scenario instead" · "the
live profile's scheduling.triggers block inline with the diff".

Fix: for a protected/review step, include the full post-image of each changed file and a short caller index
(the definitions the diff references or is called by). Acceptance: a review/rework step can confirm a parity or
contract claim by reading, without reconstructing from diff context.
