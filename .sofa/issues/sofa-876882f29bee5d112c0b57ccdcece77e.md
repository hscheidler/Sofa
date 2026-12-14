---
schema: 1
id: sofa-876882f29bee5d112c0b57ccdcece77e
title: Declare planning_order in both profiles and validate it
type: task
created: '2026-12-13T23:05:42Z'
author: sofa
source: null
external_ref: sofa:task:sofa-876882f29bee5d112c0b57ccdcece77e
links:
- type: parent-child
  target: sofa-lfjry7uphwe36mra
- type: validates
  target: sofa-9bc43493b8eb5db3e9392150108fa9b7
attachments: []
---

Add optional `scheduling.planning_order` validation in `profile.validate_profile` (src/sofa/profile.py:183-229, beside the concurrency requires): when present it must be a nonempty list of unique strings `proc.step`, `proc` in `p["processes"]`, `step` in that process graph (profile.py:224-229 builds graph lists). Absent key stays legal; project-local profiles keep loading.
Declare the key in config/process/process.mvp.yaml:372 and config/process/process.sofa.yaml:398, beside `selection`.
Value rule: exact reverse of today's `project_planner.steps` emission (src/sofa/project_planner.py:71-131), so served behaviour is unchanged (criteria C8). That reversal is: internal-defect.reproduce first (emitted last at project_planner.py:124-131), then validate-and-merge.merge, validate-and-merge.adversarial-review, implement.review-prepare, implement.verify-quality, implement.verify-done, implement.check-build, implement.implement, implement.protect-tests, implement.related-tasks, implement.worktree, then process groups imported-ktlo, imported-refactoring, enhancement, unreproducible, internal-defect, internal-intake, each graph reversed. Sofa extras: imported-ktlo.assess-finding, enhancement.understand-problem/scope-check/design, internal-defect.bisect-blame, each in its reversed position.
This differs from the design sketch (which placed merge/adversarial-review/reproduce after implement): the sketch is not today's reversal, and C8 requires equality with today's served order.
Add `tests/sofa/test_profile.py::ProfileTests.test_planning_order_declares_served_keys`: both profiles load; every key valid per rule; no duplicates; nonempty. Red before change (key absent).
Invariants: no served-order change in this task; bad entry rejected at load.
