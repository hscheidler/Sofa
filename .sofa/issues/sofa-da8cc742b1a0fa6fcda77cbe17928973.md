---
schema: 1
id: sofa-da8cc742b1a0fa6fcda77cbe17928973
title: 'Acceptance: C4-pending-drop-pinned'
type: chore
created: '2026-12-14T11:19:09Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-da8cc742b1a0fa6fcda77cbe17928973
links: []
attachments: []
---

{"artifact":"tests/sofa/test_prove_guards_pending_stale_drop.py (to add)","check":"PYTHONPATH=src python -m unittest tests.sofa.test_prove_guards_pending_stale_drop -v","expected":"pending case returning proof='fail' detail 'the declared mutation did not apply' is attempted once and absent from returned proofs; test is absent now and must be green after","id":"C4-pending-drop-pinned","kind":"executable"}
