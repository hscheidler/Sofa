---
schema: 1
id: sofa-ypjzdfnochnuodgm
title: Read the assertion body of…
type: chore
created: '2026-12-16T21:13:32Z'
author: sofa
source: null
external_ref: sofa:review-finding:5475d094532453e4baf519316b938b6beb6b3e7d564f2e5cc7f524a19495296a
links:
- type: discovered-from
  target: sofa-85a08c042d157b0811a29ac1442c143c
- type: blocks
  target: sofa-ojxphxwgazebati4
attachments: []
---

Independently found by the review of sofa-85a08c042d157b0811a29ac1442c143c (pull request #298) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_profile.py::ProfileTests.test_planning_order_equals_the_served_step_reversal (head 2b0084db)
scenario: A maintainer reads the profile test name to learn the planning-order contract and infers a reversal is still part of the served order, while config/process/README.md:16-22 states the queue-presence reversal is gone and the shipped lists reproduce the served order directly.
expected: The case name describes the contract it pins after the reversal removal, or a filed item tracks the reconciliation.
observed: The head test inventory (revision 2b0084db) still lists a reversal-referencing name beside the new no-reversal documentation; the suite is green at head, so the assertion body matches head behavior and at least the name is inconsistent with the documented contract.
evidence: Supplied head test inventory lists tests.sofa.test_profile.ProfileTests.test_planning_order_equals_the_served_step_reversal; supplied head README sources carry the no-reversal fallback and controller-unchanged contract; unit suite 846/846 exit 0. The assertion body and controller source were not supplied, so which side is stale is not established.
suggested fix: Read the assertion body of ProfileTests.test_planning_order_equals_the_served_step_reversal and rename the case to the contract it now pins; if the body still encodes reversal semantics, the README fallback/controller claims are wrong and must be corrected in this change and re-reviewed instead.
