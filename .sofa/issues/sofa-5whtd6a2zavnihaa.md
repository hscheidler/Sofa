---
schema: 1
id: sofa-5whtd6a2zavnihaa
title: Rewrite the Contract-tests sentence to scope the no-edit claim to its authoring…
type: chore
created: '2026-12-15T07:53:36Z'
author: sofa
source: null
external_ref: sofa:review-finding:7b0ae952076c0a79a5b241e008938002ca2782debefe77b7fa56f0415ac11ffa
links:
- type: discovered-from
  target: sofa-57b4edd026ce4a1c21f846122cfefbe9
attachments: []
---

Independently found by the review of sofa-57b4edd026ce4a1c21f846122cfefbe9 (pull request #153) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: docs/design/dashboard-design.md Contract tests section, pre-existing sentence per verify design_promises ('registered guard protected, this task does not edit it'); exact line not in the supplied diff
scenario: A reader of the design doc's Contract tests section concludes the registered design guard file is never edited by tasks, while repo history (this change) edits REQUIRED_NEEDLES under a criterion mandate.
expected: The section describes guard-edit policy without a now-false blanket no-edit claim, or scopes the claim to the task that wrote it.
observed: The sentence predates this change and is quoted by the verify step as an unkept promise ('criteria mandate supersedes'); the supplied diff edits tests/sofa/test_dashboard_design_guard.py exactly as C4 mandates. The prose was not written or required by this change, so it is filed as its own item and does not hold this pull request.
evidence: Verify design_promises entry quotes the promise and marks it unkept with justification; the sentence text is not visible in the supplied diff hunk, so presence rests on the verify read.
suggested fix: Rewrite the Contract-tests sentence to scope the no-edit claim to its authoring task and state that later criteria may extend REQUIRED_NEEDLES (as C4 did), or drop the clause.
