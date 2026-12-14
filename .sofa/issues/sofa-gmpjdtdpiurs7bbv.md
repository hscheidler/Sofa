---
schema: 1
id: sofa-gmpjdtdpiurs7bbv
title: Rewrite the C1 artifact reference from…
type: chore
created: '2026-12-13T12:39:56Z'
author: sofa
source: null
external_ref: sofa:review-finding:7bd29a369e11eb7d565da2f6bdcac3a61f1bde201b961f3b2cc084cbb65d237b
links:
- type: discovered-from
  target: sofa-883ddc50461b6f10462ba4378c77c05d
- type: blocks
  target: sofa-l57tu6xucnlt3ki3
attachments: []
---

Independently found by the review of sofa-883ddc50461b6f10462ba4378c77c05d (pull request #101) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: task criterion C1-stale-claim-gone artifact field names tests/sofa/test_dashboard_sensor_consistency.py; the actual protected check lives in tests/sofa/test_dashboard_sensor_retarget_guard.py (case test_the_no_network_claim_is_retargeted_not_duplicated)
scenario: A later verifier runs the C1 bound-check named in the criterion's artifact and finds no such module in the tree or inventory.
expected: Each done criterion's artifact pointer names the file that carries the check.
observed: tests/sofa/test_dashboard_sensor_consistency.py exists neither in the tree nor in the test inventory; count arithmetic 572+6=578 confirms the head case set without it. C1's substance is verified by the retarget-guard case plus the executed 578/578 suite and the deletion hunk, so the criterion passed on real evidence despite the dead pointer.
evidence: verification.could_not_verify entry; test_inventory contains no such module; the implement diff adds tests/sofa/test_dashboard_sensor_retarget_guard.py instead.
suggested fix: Rewrite the C1 artifact reference from tests/sofa/test_dashboard_sensor_consistency.py to tests/sofa/test_dashboard_sensor_retarget_guard.py at the next criterion-edit opportunity.
