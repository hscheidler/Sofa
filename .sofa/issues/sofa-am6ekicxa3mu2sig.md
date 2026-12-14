---
schema: 1
id: sofa-am6ekicxa3mu2sig
title: rewrite C1's artifact reference from…
type: chore
created: '2026-12-13T12:39:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:4c6822e5589635c6945bae23b4ddd9df1b79fd31133dd438e723a49de96f93b7
links:
- type: discovered-from
  target: sofa-883ddc50461b6f10462ba4378c77c05d
- type: duplicates
  target: sofa-gmpjdtdpiurs7bbv
attachments: []
---

Independently found by the review of sofa-883ddc50461b6f10462ba4378c77c05d (pull request #101) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: task sofa-883ddc50 done criteria, criterion C1-stale-claim-gone, artifact field (not repo code)
scenario: a later verify or review round executes C1 as written: its bound check targets tests/sofa/test_dashboard_sensor_consistency.py, which is absent from the tree and the test inventory
expected: C1's artifact is a real protected file whose case enforces the stale-claim-gone property
observed: the referenced module exists nowhere (count arithmetic 572+6=578 confirms absence); the property is actually enforced by tests/sofa/test_dashboard_sensor_retarget_guard.py case test_the_no_network_claim_is_retargeted_not_duplicated plus the self-check test_the_stale_no_network_claim_is_gone; C1 substance was verified from executed evidence
evidence: verify could_not_verify entry for C1; retarget guard file present and green in inventory and executed suite; verify retrospective friction field already records the re-derivation cost this mismatch caused
suggested fix: rewrite C1's artifact reference from tests/sofa/test_dashboard_sensor_consistency.py to tests/sofa/test_dashboard_sensor_retarget_guard.py (case test_the_no_network_claim_is_retargeted_not_duplicated); metadata edit only, this pull request is unaffected and must not wait for it
