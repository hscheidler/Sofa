---
schema: 1
id: sofa-280adfad00ced731f3fb3d4ad47badad
title: 'Acceptance: C3'
type: chore
created: '2026-12-15T06:57:24Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-280adfad00ced731f3fb3d4ad47badad
links: []
attachments: []
---

{"artifact":"tests/sofa/test_stamp_bytes_value.py(2) / discover","check":"New test builds fixture from tests/sofa/test_profile_declared.py:46-58 (temp repo, operator.json, ledger touch, cfg, template) and independently recomputes stamp.","expected":"bindings(repo,cfg,template)[4] == digest(encode([template, op, versions]).encode()); equal whether digest takes .encode() directly or through stamp_bytes.","id":"C3","kind":"executable"}
