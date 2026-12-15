---
schema: 1
id: sofa-bd2tlm5okf3al2sp
title: 'file as its own item: guard the canonical-state parse, report ''unreadable…'
type: chore
created: '2026-12-13T23:58:53Z'
author: sofa
source: null
external_ref: sofa:review-finding:f9e5a7ff4cab6a7d39e0b2150d713c1a9f91e643ce9a2c4ca4dcacc2bfb4f92d
links:
- type: discovered-from
  target: sofa-bac9a95c6f6e04f8025096f5949d4622
attachments: []
---

Independently found by the review of sofa-bac9a95c6f6e04f8025096f5949d4622 (pull request #103) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py - reconcile master-loop canonical-state parse (state = json.loads(self._state_path(iid).read_text(...))), also reached via the new _adopt and _park get call sites
scenario: canonical pair whose state file bytes are invalid JSON; reconcile's whole drift report aborts with JSONDecodeError and returns nothing
expected: a corrupt state half is named in a problem string and the scan continues, as the park path now does
observed: the master-loop parse is unguarded; the supplied base hunk shows the identical unguarded json.loads at base 9aa84a4, so the crash exposure predates this change; this change adds _adopt and _park's get on the same input class but neither causes nor widens the base exposure
evidence: base hunk of the supplied diff at 9aa84a4; guard proofs and the 621-green suite contain no malformed-canonical-state case; static trace
suggested fix: file as its own item: guard the canonical-state parse, report 'unreadable state: {path.name}', continue the scan; must not gate this pull request
