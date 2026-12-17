---
schema: 1
id: sofa-iv3hglajp7mxylfj
title: 'Filed as its own work item: add an integration test (or recorded run evidence)…'
type: chore
created: '2026-12-15T07:52:22Z'
author: sofa
source: null
external_ref: sofa:review-finding:7aca56119e4e6e5c596a17f072e8e0ba0e2ac569cc680f2db1a0b02c62404cc6
links:
- type: discovered-from
  target: sofa-ef4a9f6cab769159d5b60312130db2e0
- type: blocks
  target: sofa-dqlyozw6z3wlnrhw
attachments: []
---

Independently found by the review of sofa-ef4a9f6cab769159d5b60312130db2e0 (pull request #154) and filed rather than fixed there.

severity: unknown
attribution: pre-existing-unrelated
location: tests/sofa/test_implement.py (ProveGuardsTests :180-211, ProveGuardStaleRecordTests) and src/sofa/implement.py:744-746, :1009; src/sofa/promote.py:118
scenario: A reader of the task metadata (promote) or the step machine consumes a skipped record in composition with other proof values in a way unit stubs do not reproduce; nothing in the evidence would have caught a composition-only defect.
expected: The protect-tests correction loop with a live proof='skipped' record flowing through advance's filter and promote's reader would be evidenced by an integration-level test or a recorded run showing the skipped record consumed without rework; the criterion set covers it only via unit-level pins.
observed: No supplied test or check drives the full loop: prove_guards writing a skipped record into impl['guard_proofs'], advance's filter at implement.py:1010 deciding no rework, and promote.py:118 consuming the list for the report. The unit tests pin each stage separately (skipped record shape; filter text; reader default), and the C2 mutation covers the filter line, but the composed path with a real skipped value is unexercised; the suite never produces a live skipped record this round (all guard mutations applied, so no prove_guards run in the suite hit the stale branch with real pending state).
evidence: The runner records only {'passed': 757, 'total': 757}; failures [] is the empty-success encoding, not a per-case ledger. The verification handover itself states 'ProveGuardsTests passed inside the full suite; only suite counts supplied'. No mutation executes the skipped append as a live skip; all 8 declared mutations applied (proofs all 'pass').
suggested fix: Filed as its own work item: add an integration test (or recorded run evidence) that drives a stale pending guard through prove_guards → impl['guard_proofs'] → the advance filter → promote reader with proof='skipped', asserting no protect-tests correction is scheduled and promote renders the skipped entry. This change must not be held for it.
