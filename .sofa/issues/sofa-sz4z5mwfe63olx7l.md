---
schema: 1
id: sofa-sz4z5mwfe63olx7l
title: 'File as its own work item: extend…'
type: chore
created: '2026-12-14T08:58:25Z'
author: sofa
source: null
external_ref: sofa:review-finding:42e5968880c01ddd5c256ccf4154b5fb21ffa0d753e0758c39063f788a8c5cfc
links:
- type: discovered-from
  target: sofa-477f8de0d1ecf89b0882dc858a56b24e
- type: blocks
  target: sofa-k627tmnaewx4lbds
attachments: []
---

Independently found by the review of sofa-477f8de0d1ecf89b0882dc858a56b24e (pull request #136) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_runner.py ScopeCheckVocabularyGuard.test_dedupe_and_classify_keep_their_vocabulary (assertion gap); branch src/sofa/runner.py:163-168
scenario: A future edit adds 'classify-indirect' to the unrated tuple or otherwise routes classify-indirect into the empty-vocabulary branch; the classify-indirect prompt silently loses its classification vocabulary while every ScopeCheckVocabularyGuard assertion still passes.
expected: A guard fails when classify-indirect loses the full classification vocabulary, as the guard class docstring claims ('or if classify/classify-indirect are swept into the exemption').
observed: The boundary case pins the full vocabulary only for classify; under a classify-indirect-only sweep the classify assertion is untouched, the dedupe and scope-check assertions are unaffected, and no case fails. The executed C5 mutation caught the swept-vocabulary regression via the classify assertion, which does not fire when only classify-indirect is swept. No supplied evidence shows any other pin for classify-indirect's vocabulary.
evidence: Head code read: classify-indirect falls through to the textually unchanged full-vocabulary else branch, so head is correct today; guard_proofs C5 shows detection of the both-swept case comes from assertIn('Project vocabulary:', classify prompt); the new guard contains no classify-indirect assertion.
suggested fix: File as its own work item: extend test_dedupe_and_classify_keep_their_vocabulary (or add a case) in tests/sofa/test_runner.py to build bundle_for_step for step='classify-indirect' and assertIn('Project vocabulary:', prompt); align the class docstring's claimed failure conditions with what the assertions actually catch. Not part of this pull request.
