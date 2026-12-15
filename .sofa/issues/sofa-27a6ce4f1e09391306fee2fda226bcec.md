---
schema: 1
id: sofa-27a6ce4f1e09391306fee2fda226bcec
title: 'Acceptance: c2'
type: chore
created: '2026-12-14T13:39:07Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-27a6ce4f1e09391306fee2fda226bcec
links: []
attachments: []
---

{"artifact":"tests/sofa/test_review_result_severity_merge.py","check":"Same two findings in reverse order ('unknown' first, 'critical' second); call review_result.","expected":"Merged record stores severity 'critical' and its evidence text; the replaced 'unknown' entry is recorded, not silently dropped.","id":"c2","kind":"executable"}
