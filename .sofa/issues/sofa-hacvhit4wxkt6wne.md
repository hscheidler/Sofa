---
schema: 1
id: sofa-hacvhit4wxkt6wne
title: File a follow-up item to define the pool-entry/search-row key vocabulary once…
type: chore
created: '2026-12-15T14:44:41Z'
author: sofa
source: null
external_ref: sofa:review-finding:200db05975073594056d57370ce56024db30beb78f34752b59dba72e593942be
links:
- type: discovered-from
  target: sofa-40c15ac0ba81f1df81cb65dcd3c60bf6
attachments: []
---

Independently found by the review of sofa-40c15ac0ba81f1df81cb65dcd3c60bf6 (pull request #216) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/planning.py:299-306 (pool entry literal) vs src/sofa/runner.py:448-456 (search_row)
scenario: A later change adds or renames a field on the planning pool entry (as this change did for type/links) without touching search_row, or vice versa.
expected: The two projections of the same tracker row stay consistent, or drift is caught by a named guard at the seam.
observed: The key vocabulary of a pool entry (id,title,description,path,labels,status,closed_at plus optional type/links) and the search row (the same nine keys) are hand-maintained on both sides of the planning/runner seam with no shared definition; search_row reads with .get, so a renamed pool key would silently surface as None/[] in search results rather than failing. The pattern predates this change (base already projected rows independently on each side); this change narrows the drift surface by centralizing the runner side in search_row and pins the current seam via the C2 guard and EveryResearchStepGetsThePool, but the seam is asserted end-to-end only on ids for planning-produced rows.
evidence: Base diff context: filtered branch inlined its own 3-key projection at src/sofa/runner.py before the change; the seam duplication is inherited, not introduced. C2 guard (mutation-proven) pins the 9-key shape for hand-built pool rows through both branches; the planning-side entry shape with type/links is exercised by EveryResearchStepGetsThePool (ids asserted; full 9-key equality on planning-produced rows is asserted only by the C2 hand-built path).
suggested fix: File a follow-up item to define the pool-entry/search-row key vocabulary once (a shared row-shape constant or a single projection function both modules call) and extend the C2 guard to assert the full 9-key row shape on rows produced by step_context from store rows, closing the seam end to end.
