---
schema: 1
id: sofa-08acaf4cdf77d9042fd1f713efa9a888
title: 'Acceptance: C1-search-no-abort'
type: chore
created: '2026-12-16T19:53:12Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-08acaf4cdf77d9042fd1f713efa9a888
links: []
attachments: []
---

{"artifact":"tests/ottoman/test_store.py","check":"tests.ottoman.test_store.MemoryExpiresTests.test_non_string_expires_does_not_abort_scan (new; Tracker(tmpdir) fixture like tests/ottoman/test_store.py:155)","expected":"memory_search() returns keys [bad-free note A, note Z] with no TypeError; note sorted after bad note reachable; bad note skipped, not fatal","id":"C1-search-no-abort","kind":"executable"}
