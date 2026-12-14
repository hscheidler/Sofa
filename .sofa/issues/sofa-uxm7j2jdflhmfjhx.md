---
schema: 1
id: sofa-uxm7j2jdflhmfjhx
title: File a separate work item to extend the pinned project checks in…
type: chore
created: '2026-12-13T22:11:09Z'
author: sofa
source: null
external_ref: sofa:review-finding:6a7b49c661a77d40ec7dbee5bfdbdbe62b967835dfa571392885e96fa7e75001
links:
- type: discovered-from
  target: sofa-5122e89a1450baa2d35a16bd360da4a9
- type: duplicates
  target: sofa-ic4ufb7tdfbyc7nr
attachments: []
---

Independently found by the review of sofa-5122e89a1450baa2d35a16bd360da4a9 (pull request #110) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: config/process/process.sofa.yaml:322-325 (pinned discover pattern test_*.py) and tests/sofa/delivery_conformance.py:234-364 (ReviewResumeAfterKill)
scenario: The runner or CI executes the pinned project checks; the new ReviewResumeAfterKill sandbox case, like the pre-existing CompiledDelivery and recovery_conformance cases, never runs because its module name does not match the test_*.py discovery pattern. A future regression in the end-to-end kill/relaunch resume path (a settled perspective re-run, or the relaunch blocking on a lock held at the stop point) stays invisible to CI until someone runs the sandbox by hand.
expected: End-to-end per-perspective resume promises (perspective 1: 0 transport calls on relaunch; perspectives 2..n: 1 each; sum equals len(perspectives)) execute in CI against the real ledger and Delivery.advance, like every registered unit sensor.
observed: The runner executed only the pinned pattern: 643/643 with baseline 640/640 reconciled as +3 = exactly the three new unit guard cases in tests/sofa/test_review_resume_guards.py; ReviewResumeAfterKill is absent from the test inventory because delivery_conformance.py sits outside the pattern. Its assertions are verified present by diff only; its core promise (settled-run reuse without re-admitting or re-invoking transport) is mutation-proven at unit level by SettledPerspectiveReuse (proof pass).
evidence: Runner checks at head 2221080f4321b9bada5a96e49738241cb45515c1: lint exit 0, types exit 0, unit-tests 643/643 exit 0 for the discover pattern test_*.py; guard_proofs show SettledPerspectiveReuse failed under the src/sofa/delivery.py:297 reuse-drop mutation; the verification handover states the runner did not execute the conformance case end-to-end and the per-perspective count stays sandbox-only.
suggested fix: File a separate work item to extend the pinned project checks in config/process/process.sofa.yaml (or add a runner step) that executes the conformance sandboxes tests/sofa/delivery_conformance.py and tests/sofa/recovery_conformance.py so kill/relaunch resume behavior runs in CI; this pull request stays unblocked.
