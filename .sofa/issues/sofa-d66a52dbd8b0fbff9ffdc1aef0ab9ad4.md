---
schema: 1
id: sofa-d66a52dbd8b0fbff9ffdc1aef0ab9ad4
title: 'Acceptance: c11-bad-history-tolerated'
type: chore
created: '2026-12-13T17:04:19Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-d66a52dbd8b0fbff9ffdc1aef0ab9ad4
links: []
attachments: []
---

{"artifact":"src/ottoman/store.py:132-136","check":"new test: after create, delete history/<id>.jsonl, reconcile(); recreate with a non-JSON trailing line, reconcile()","expected":"both return [] and never raise OSError/ValueError","id":"c11-bad-history-tolerated","kind":"executable"}
