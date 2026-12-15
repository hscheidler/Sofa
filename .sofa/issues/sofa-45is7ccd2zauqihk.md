---
schema: 1
id: sofa-45is7ccd2zauqihk
title: Extend the verify-done machine gate (or a successor check) to fail when a pass…
type: chore
created: '2026-12-14T09:16:37Z'
author: sofa
source: null
external_ref: sofa:review-finding:b4091550fb5708de9a2c7088cfb18ef4c2c042676fc6e85964e342d888e5602f
links:
- type: discovered-from
  target: sofa-3989c70a43b07fbf9cc53c1a40b39eae
attachments: []
---

Independently found by the review of sofa-3989c70a43b07fbf9cc53c1a40b39eae (pull request #130) and filed rather than fixed there.

severity: major
attribution: pre-existing-unrelated
location: src/sofa/delivery.py:173-182 (check_verification, deliberately untouched per C11)
scenario: A verify-done model returns pass for a criterion whose executed criterion_checks record shows a nonzero exit, or returns unverifiable for a criterion that has an executed record. check_verification validates only the {id,verdict,evidence} shape, all-pass, and no missing/duplicate ids, so the gate accepts whatever the model claims about the records.
expected: The machine gate rejects a pass verdict contradicted by its executed record's exit status/output, symmetric with the new prompt rule that forbids scoring an executed record unverifiable.
observed: The gate never cross-checks verdicts against records. The hole predates this change (on main, model verdicts were shape-checked only); this change supplies the records that make the cross-check possible but does not add it, and its new contract text constrains only the unverifiable direction, not pass-on-failure.
evidence: C11 guard proof executed by the runner: mutating check_verification to relax the missing/duplicate refusal fails the bound case, and the diff touches no line of the function; DELIVERY_CONTRACTS verify-done text added by this change states only 'a record with status executed cannot be unverifiable'.
suggested fix: Extend the verify-done machine gate (or a successor check) to fail when a pass verdict contradicts its executed record's nonzero exit and when a criterion with an executed record is scored unverifiable; file as its own item.
