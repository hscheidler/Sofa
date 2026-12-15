---
schema: 1
id: sofa-0d5e36a7a258fbe2d7fb54c3abd688d5
title: Run the full gate and confirm diff scope
type: task
created: '2026-12-14T03:23:27Z'
author: sofa
source: null
external_ref: sofa:task:sofa-0d5e36a7a258fbe2d7fb54c3abd688d5
links:
- type: parent-child
  target: sofa-3bm3y4vv4pjzwvv5
- type: validates
  target: sofa-dd2a4941188d25681f2d5666fcde5a19
- type: validates
  target: sofa-dc82fec5a4ba8d0da8fd1215d5150181
- type: blocks
  target: sofa-f0fe467098edb52c2e0022a0a642a4c2
- type: blocks
  target: sofa-2ppnfr2po3nfmjb5
attachments: []
---

Run lint, types and the full unfiltered suite on the merged revision of T1+T2; confirm the only changed files are src/sofa/project.py and tests/sofa/test_dashboard.py, and that tests/sofa/test_project_usage_metavar.py is unmodified (protected reproduction, C1). Capture git diff --stat for the record. If the suite shows any failure outside the two changed files, stop and report rather than editing further.
