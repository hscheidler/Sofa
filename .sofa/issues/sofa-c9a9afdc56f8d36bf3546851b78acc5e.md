---
schema: 1
id: sofa-c9a9afdc56f8d36bf3546851b78acc5e
title: 'Acceptance: c1-missing-unshare-refused-early'
type: chore
created: '2026-12-15T06:33:58Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-c9a9afdc56f8d36bf3546851b78acc5e
links: []
attachments: []
---

{"artifact":"tests/sofa/test_research.py","check":"Patch shutil.which so bwrap resolves and unshare does not; patch subprocess.run to AssertionError('must not spawn'); call research.check_sandbox().","expected":"Refused raised naming unshare; subprocess.run never called.","id":"c1-missing-unshare-refused-early","kind":"executable"}
