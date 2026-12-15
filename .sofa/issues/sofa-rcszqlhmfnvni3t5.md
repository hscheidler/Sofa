---
schema: 1
id: sofa-rcszqlhmfnvni3t5
title: Do not escalate a review to a person when the open-set growth is minor or a
  restatement
type: chore
created: '2026-12-14T03:48:57Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-r2d7sosluoges3u7
attachments: []
---

# Do not escalate a review to a person when the open-set growth is minor or a restatement

## Observed

`Promoter.review_convergence` escalates a rework review to a human gate whenever the open set simply grew:
`if len(open_findings) > len(prior): return "the open findings grew from %d to %d"`. The severity and novelty of
the newcomers are not considered.

Live cases:
- `sofa-115d644` — escalated "grew from 1 to 7", but all **8** open findings are **minor** and are **one finding**
  (`guards[0].mutation on the find_followup probe, src/sofa/promote.py:246`), restated once per review
  perspective (each phrasing gives a different signature). The finding itself says *"No code change expected —
  this is the missing measurement, not a defect in the probe."* A person was gated for nothing actionable.
- `sofa-e6768c5d` — "grew 8 to 17"; `sofa-b404d1d` — "grew 4 to 6" (7 of 10 open are one guard-declaration
  finding restated); `sofa-bac9a95` — 20 open, mostly restatements.

Four of the current gates are this pattern, so the operator sees a growing wall of review escalations.

## Expected

The escalation targets a genuinely new problem, not a bigger count:
- a growth made up only of **minor/trivial** findings is not worth a human decision — the `minor -> polish` route
  (fix, checks re-run, merge without a new review) already handles it; and
- findings that are the **same defect restated** should not count as growth (the cross-perspective key still
  differs on free-text `scenario`, so the count inflates — tracked separately by sofa-9b06dca /
  sofa-qhltwxwkh5zwey).

## Gap

The review can be pushed to a person by the *count* growing while nothing merge-blocking is new. This is the
dominant source of the project's open human gates. The severity route already distinguishes
`critical/blocked -> gate`, `major/unknown/reject -> rework`, `minor/trivial -> polish`; the escalation ignores it.

## Acceptance

- `review_convergence` does not escalate when every newcomer is minor/trivial (or a restatement); such a round
  goes to polish, not to a gate.
- A test pins: a rework round whose open set grows but whose newcomers are all minor does not escalate; a round
  with a new major does.
