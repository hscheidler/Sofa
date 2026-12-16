---
schema: 1
id: sofa-pbrllpywlzzxxzfi
title: None further; restated addressed
type: chore
created: '2026-12-16T06:10:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:4ca8ccd3974ffcf188bee650f6e6e411d4828fb958bbcd5e79d690a349bc7aaf
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: duplicates
  target: sofa-vujsrckxs63fhgxa
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/promote.py review_convergence, the previous_open block
scenario: A maintainer audits review_convergence's escalation operand to judge whether a restated or escalated finding is classified correctly.
expected: The comment states what the isinstance guard defends against and that an explicit empty dict is not treated as absent.
observed: What changed: the comment now covers every shape the two defensive steps handle — missing or None open falls back to findings, the TypeError crash this fixes, 'An explicit `{}` is NOT absent', and 'a record of any other shape (a non-dict) likewise degrades to an empty set'. The auditor no longer needs to re-derive the shapes.
evidence: Diff hunk for src/sofa/promote.py review_convergence shows the expanded comment naming the isinstance guard and the explicit-{} semantics; implementer response 4ca8ccd confirms the comment change.
suggested fix: None further; restated addressed.
