---
schema: 1
id: sofa-ikafbts2mro42n7d
title: 'File a separate work item: add a discoverable driver (conformance command
  or…'
type: chore
created: '2026-12-16T23:41:15Z'
author: sofa
source: null
external_ref: sofa:review-finding:12b173e9a60d8dcc6cf0822d61ad5d416e94261c408a446e83b6161beb0aeca6
links:
- type: discovered-from
  target: sofa-ffae93f15f5892d813c136c31d86dea6
- type: duplicates
  target: sofa-hkp4yauoi47ychla
attachments: []
---

Independently found by the review of sofa-ffae93f15f5892d813c136c31d86dea6 (pull request #306) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/delivery_conformance.py:124-183
scenario: A maintainer wants runtime proof that a rework round hands reviewers a delta naming the rejecting review's head and excluding unchanged files; no discoverable runner check executes the CompiledDelivery rework scenario because the file sits outside the test_*.py discovery pattern.
expected: The behavioral rework-delta promise would have at least one runtime execution among the project's checks, not only mutation-proved source pins plus an unexecuted sandbox.
observed: The guard file's own docstring declares the sandbox a conformance fixture outside unit discovery; runner checks cover lint, mypy and test_*.py only, so c2/c3 rest on executed guard pins and a diff read alone.
evidence: Discovery pattern test_*.py excludes tests/sofa/delivery_conformance.py; tests/sofa/test_review_delta_guards.py docstring states the sandbox is not a registered unit sensor; all four guard mutation proofs pass (the pins bind the production file) but none executes the delta path at runtime.
suggested fix: File a separate work item: add a discoverable driver (conformance command or discovery-pattern entry) that executes the CompiledDelivery rework scenario so the runtime rework-delta promise gains a runner-executed check. Filed as its own item; it must not hold this pull request.
