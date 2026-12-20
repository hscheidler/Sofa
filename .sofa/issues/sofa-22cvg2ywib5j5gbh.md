---
schema: 1
id: sofa-22cvg2ywib5j5gbh
title: 'File as its own refactoring item: delegate the final block to…'
type: chore
created: '2026-12-16T23:55:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:cc77326337abce9af8ecbaa15549b88276f1c75fe577790b83afeb4ae17f123c
links:
- type: discovered-from
  target: sofa-679a13a6f55b60f38ea987ba0748c82d
attachments: []
---

Independently found by the review of sofa-679a13a6f55b60f38ea987ba0748c82d (pull request #307) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/runner.py:747-752 (inline final block) vs src/sofa/runner.py:374-381 (validate_step body)
scenario: A maintainer adds a third condition to the tree handover, or to the planning gate (guarded by dispatch's planning flag in the final block and by bundle['step'] != 'separate-defects' in validate_step), in one copy only; the corrective loop and the final answer then disagree about whether and how citations resolve.
expected: One implementation of the final-answer validation policy.
observed: Two: validate_step (result plus optional-tree checked_output plus Refused→ValueError) and the inline final block (result plus optional-tree checked_output, where Refused propagates as Refused). This diff extended both copies consistently rather than collapsing them; the duplication itself exists on main at base 19f8318a.
evidence: The removed lines at base show the identical final block calling checked_output directly before this change; the diff threads the tree through both copies.
suggested fix: File as its own refactoring item: delegate the final block to validate_step(pin, item, bundle, context, text, tree=answer_tree) once converting the final answer's Refused to ValueError is accepted and checked; it must never hold this pull request.
