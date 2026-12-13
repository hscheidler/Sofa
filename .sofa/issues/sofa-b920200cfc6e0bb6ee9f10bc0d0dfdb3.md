---
schema: 1
id: sofa-b920200cfc6e0bb6ee9f10bc0d0dfdb3
title: 'Acceptance: c12-missing-state-precedence'
type: chore
created: '2026-12-13T17:04:19Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-b920200cfc6e0bb6ee9f10bc0d0dfdb3
links: []
attachments: []
---

{"artifact":"src/ottoman/store.py:399-400","check":"existing test tests/ottoman/test_store.py:160 plus a new assertion that a deleted state reports the missing-state text, not a hash problem","expected":"problem contains 'missing state for <iid>' and no hash mismatch for that iid","id":"c12-missing-state-precedence","kind":"executable"}
