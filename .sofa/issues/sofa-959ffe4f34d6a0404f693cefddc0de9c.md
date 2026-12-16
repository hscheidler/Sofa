---
schema: 1
id: sofa-959ffe4f34d6a0404f693cefddc0de9c
title: Add prose sensor for Contract-tests guard-edit policy wording
type: task
created: '2026-12-15T11:41:40Z'
author: sofa
source: null
external_ref: sofa:task:sofa-959ffe4f34d6a0404f693cefddc0de9c
links:
- type: discovered-from
  target: sofa-5whtd6a2zavnihaa
- type: validates
  target: sofa-1c02e42f1a4360a7211e6209cb639e1a
- type: validates
  target: sofa-80705a5a1c551ac92f7199370176c0f7
attachments: []
---

Make guard-edit policy prose in docs/design/dashboard-design.md Contract-tests section (docs/design/dashboard-design.md:99-101) carry a registered sensor, so a no-edit claim that later guard edits contradict fails a test instead of surviving until manual review.

Work:
- Add to tests/sofa/test_dashboard_design_contract_claim.py (created by the defect fix, absent in /source) a case asserting: if the Contract-tests section states the registered guard is not edited, the section must also state that later criteria may extend REQUIRED_NEEDLES.
- Drive the assertion over a fixture doc string so a fault condition is constructible.
- Keep the file separate from tests/sofa/test_dashboard_design_guard.py:9-19 and test_dashboard_design_needles_guard.py:18-24; do not add or reword their needles.

Mechanism: build-time contract assertion (prose guard). Parent task sofa-5whtd6a2zavnihaa rewrites the sentence; this task supplies the detector.
Cost: one test file, no runtime cost; executed only under the unit-test run.

Already covered (note, not re-filed): needle pins in test_dashboard_design_guard.py:9-19 and test_dashboard_design_needles_guard.py:18-24 already catch a dropped promise element; test_dashboard_docstring_guard.py catches docstring claim drift. Neither reads guard-edit policy prose, hence the gap.
