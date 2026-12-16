---
schema: 1
id: sofa-bc8d28d1ea81ab0fc0c7a9c730ed4ef4
title: 'Acceptance: c1'
type: chore
created: '2026-12-15T13:22:04Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-bc8d28d1ea81ab0fc0c7a9c730ed4ef4
links: []
attachments: []
---

{"artifact":"tests/ottoman/test_store.py (new case) plus status/health test","check":"Create issue, unlink issues/<id>.md, keep issues/<id>.state.json and history/<id>.jsonl with created event; run operator health/status path that invokes reconcile.","expected":"Output names the id and '<id>.state.json'; history/<id>.jsonl gains a reconcile event naming same id; state file still present; no master file created.","id":"c1","kind":"executable"}
