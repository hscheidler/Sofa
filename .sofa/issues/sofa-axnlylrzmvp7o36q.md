---
schema: 1
id: sofa-axnlylrzmvp7o36q
title: Allow verified no-op acknowledgement when rework already satisfies head
type: chore
created: '2026-12-17T07:55:28Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-gkeeeronkvmcm3tv
attachments: []
---

Retrospective evidence (last 24h): several implement/rework turns were forced to produce nonempty edits even when the supplied head already contained the requested fix or guard. Examples: "previous round's own lint failure arrived as prose; supplied test already fixes it"; "diff already carried the sweep and refusal tests"; "rework asked for guard already present"; two recent implement turns explicitly say "skill demands nonempty edits when supplied content already satisfies the criteria" and make cosmetic reflow edits.

Change: add an explicit, verified no-op/acknowledgement outcome for implement (and other editable steps where relevant): the model may report that the head already satisfies the criteria/finding with concrete file/line evidence, and the runner validates that evidence and advances without requiring cosmetic edits. Keep verification and review gates unchanged so a no-op cannot bypass missing work.

Acceptance: implement can advance without edits when supplied head already satisfies the linked criteria/finding and evidence checks pass; missing/incorrect evidence still triggers correction; no cosmetic-only edit is required; tests cover accepted and rejected no-op responses.
