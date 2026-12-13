---
schema: 1
id: sofa-prrwsyxjvdv3fmzj
title: Do not close an enhancement on a design dismissal; route not-the-intended-design
  to a human gate
type: chore
created: '2026-12-13T09:20:47Z'
author: sofa
source: null
external_ref: null
links:
- type: blocks
  target: sofa-r5qrvax75kvgskqv
- type: blocks
  target: sofa-b43yuuxybpohyte5
attachments: []
---

# Do not close an enhancement on a design dismissal; route "not the intended design" to a human gate

An enhancement request was denied and parked immediately because a reviewer judged it "not the intended
design" — `sofa-n5nedv3sm6` ("route a merge conflict as a first-class outcome") was Denied with "a merge
conflict is already routed first-class during delivery; parking for a person to reconcile is the intended
contract", and only later reopened by the operator with a concrete resolution design. The dismissal was a
*design decision made without the operator*.

Rule change: an **enhancement** cannot be closed/denied on the spot on design grounds. "Not the intended
design" is a decision only a person may make, so it must open a **human gate** (an operator decision), not a
silent park.

The reject path should:
  - not close or park an enhancement immediately; and
  - when the reason is a design/scope judgement rather than a defect or a violation, raise a human gate that
    names the item and the proposed "not the intended design" verdict, so the operator confirms or overrules.

Acceptance: a denial of an enhancement whose reason is a design dismissal produces an open operator gate
(decision), and the item is not parked/closed before the operator answers.
