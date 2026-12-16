---
schema: 1
id: sofa-mmei4pwrxkir22ea
title: 'File its own work item: locate the production checked_output call site, confirm…'
type: chore
created: '2026-12-15T16:31:04Z'
author: sofa
source: null
external_ref: sofa:review-finding:0f8b77728588089cf90c1900ba1d5bbff9dda2b68122a2d4326630a8c15b2eed
links:
- type: discovered-from
  target: sofa-080bdb8f3acc5f27bb0358222127a472
attachments: []
---

Independently found by the review of sofa-080bdb8f3acc5f27bb0358222127a472 (pull request #238) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: production checked_output call site outside src/sofa/planning.py (module not supplied; the caller that writes m['plan'] near planning.py:783)
scenario: A define-done or plan-tasks step runs in production with a design, criterion or plan touchpoint citing a path absent at base.
expected: The caller that holds the base-revision snapshot passes it as tree, so the new citation gate arms and refuses with the resolver's message.
observed: Within the supplied evidence no call site binds tree: the diff touches only planning.py and the test file, adds no caller change, and the gate arms only in the two new test cases. The implementer's handover records the same open observation. Unconfirmed rather than disproven: the production caller source was not supplied and may already pass the snapshot.
evidence: Diff scope (two files, no caller edit); implementer handover 'no supplied caller binds tree at the production checked_output call site'; suite shows tree bound only under tests.sofa.test_citation_resolution.GateWiringCase and TouchpointCase.
suggested fix: File its own work item: locate the production checked_output call site, confirm it passes the base-revision snapshot as tree (or wire it), and pin the binding with a guard case; the deciding check is reading that caller, not this pull request.
