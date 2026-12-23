---
schema: 1
id: sofa-90fc73c6396d59effac623cc09bde9f4
title: Rewrite Contract-tests guard-edit sentence; keep sensor and guard pins green
type: task
created: '2026-12-15T11:50:51Z'
author: sofa
source: null
external_ref: sofa:task:sofa-90fc73c6396d59effac623cc09bde9f4
links:
- type: parent-child
  target: sofa-5whtd6a2zavnihaa
attachments: []
---

Rewrite docs/design/dashboard-design.md:98-101 only. Replace 'The registered guard is protected: this task does not edit it, and widening its pins belongs to the protect-tests step' with text stating: guard records dashboard task pins; that task did not edit it; widening belongs to protect-tests; a later criterion whose mandate covers a missing pin may extend REQUIRED_NEEDLES in the same change (C4 precedent). Keep literal 'REQUIRED_NEEDLES' inside '## Contract tests' (:96-112). Remove substring 'this task does not edit it'. Do not touch sensor test tests/sofa/test_dashboard_design_contract_claim.py (protected). Do not edit tests/sofa/test_dashboard_design_guard.py:9-22 or tests/sofa/test_dashboard_design_needles_guard.py:17-21; their pins are unrelated literals. Keep :102-112 pins and wording intact so C4/C5/C6 stay green. Then run C1 first, then C4-C9. C6 pre-change FAIL is environmental (git init, tests/sofa/test_dashboard.py:874); record it, do not edit the guard to make it pass.
