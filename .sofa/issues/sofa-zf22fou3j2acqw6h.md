---
schema: 1
id: sofa-zf22fou3j2acqw6h
title: Re-anchor previous-finding line references to the current head before a rework
  round
type: chore
created: '2026-12-13T09:49:52Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-mawpq7jqhynua4xf
attachments: []
---

# Re-anchor previous-finding line references to the current head before a rework round

Review rework rounds waste most of their time re-locating prior findings whose line numbers have moved, and
guard narratives keep asserting state the executed run contradicts.

Retro evidence: "have prior-round line references re-anchored to head before the rework round so re-statements
locate fixes directly" · "Current-head line anchors attached to each previous finding, making the re-check a
lookup instead of a re-read of 193 lines" · "guard narratives regenerated against the current head" · "Prior-round
locations (e.g., alarm.py:93-112) no longer match head, so every re-statement needed a fresh locate".

Fix: before a rework round, attach the current-head line anchor for each previous finding (and regenerate the
guard narratives from head). Acceptance: each previous finding carries a head line anchor, and stale
narrative claims are marked against the executed run.
