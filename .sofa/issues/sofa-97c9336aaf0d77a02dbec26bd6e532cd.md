---
schema: 1
id: sofa-97c9336aaf0d77a02dbec26bd6e532cd
title: 'Wire citation_gate to strict mode (deferred until PR #253 exists)'
type: task
created: '2026-12-15T19:27:31Z'
author: sofa
source: null
external_ref: sofa:task:sofa-97c9336aaf0d77a02dbec26bd6e532cd
links:
- type: parent-child
  target: sofa-eelkdloqtiwj2ygp
- type: validates
  target: sofa-169f21de1bb1b79f77ddd46d3ad8df72
- type: validates
  target: sofa-f67b73c60e318a3e839fea2fbcb198c1
- type: blocks
  target: sofa-76316a6851c37720b6a138ad736c55dd
attachments: []
---

PROVISIONAL / NOT DISPATCHABLE. Precondition: origin/sofa/task-sofa-149376b75bc2f7eb9c27fd8a39b1671c present (git rev-parse --verify --quiet; rc=1 at 19f8318) and citation_gate exists in src/sofa/planning.py (grep -rn citation_gate src tests -> no hits at 19f8318). Then: pass strict=True from citation_gate call site, or consume the refusal message, so an unchecked citation refuses. Add/repair tests/sofa/test_citation_gate_fail_closed.py (absent at 19f8318; runner log AttributeError 'PosixPath' object has no attribute 'split' at tests/sofa/test_citation_gate_fail_closed.py). Cannot be green on its own head without the gate; do not start before precondition holds.
