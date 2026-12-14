---
schema: 1
id: sofa-s52zbuytpbhhafe7
title: 'File as its own work item, never part of this PR: record the check — regenerate…'
type: chore
created: '2026-12-14T09:16:41Z'
author: sofa
source: null
external_ref: sofa:review-finding:ead2d24e1af5f54d4843362a7ddece167997b1cc3f804ede20527cac702be2ff
links:
- type: discovered-from
  target: sofa-3989c70a43b07fbf9cc53c1a40b39eae
- type: blocks
  target: sofa-gwaucookzuvmg76h
- type: duplicates
  target: sofa-uv3jszbbnzwnccie
attachments: []
---

Independently found by the review of sofa-3989c70a43b07fbf9cc53c1a40b39eae (pull request #130) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test-inventory generation (supplied inventory of task sofa-3989c70a43b07fbf9cc53c1a40b39eae); no file in this diff
scenario: A verify-done or review consumer binds a criterion's guard case against the supplied test inventory and finds a unittest.loader._FailedTest placeholder row (e.g. tests.sofa.test_delivery) instead of the real collected case, concluding the case is missing or the module is unimportable.
expected: The inventory lists the modules and cases that the declared suite command (PYTHONPATH=src python -m unittest discover -s tests -t .) actually collects and passes.
observed: The inventory carries ~30 _FailedTest placeholder rows including tests.sofa.test_delivery, tests.sofa.test_implement and tests.sofa.test_controller_*, while the same suite passes 727/727 at head and the C11 guard probe executed tests.sofa.test_delivery.CandidateEvidence.test_failed_criterion_or_prediction_cannot_stand_in_for_review from that very module (proof pass).
evidence: Supplied test_inventory placeholder rows; checks unit-tests counts {total:727, passed:727} exit 0; guard_proofs C11 entry proof=pass running a case from tests.sofa.test_delivery; the diff touches no inventory-generating code.
suggested fix: File as its own work item, never part of this PR: record the check — regenerate the inventory in the suite's own import context and diff it against the suite collection — then either fix the generation environment or annotate each placeholder with its import-failure cause so consumers cross-check placeholders against suite counts instead of trusting them.
