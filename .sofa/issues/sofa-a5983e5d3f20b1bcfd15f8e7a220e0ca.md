---
schema: 1
id: sofa-a5983e5d3f20b1bcfd15f8e7a220e0ca
title: 'Acceptance: c2'
type: chore
created: '2026-12-14T19:34:10Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a5983e5d3f20b1bcfd15f8e7a220e0ca
links: []
attachments: []
---

{"artifact":"tests/sofa/test_runner.py ScopeCheckVocabularyGuard.test_dedupe_and_classify_keep_their_vocabulary","check":"PYTHONPATH=src python -m unittest tests.sofa.test_runner.ScopeCheckVocabularyGuard.test_dedupe_and_classify_keep_their_vocabulary -v on PR #136 head + fix","expected":"Passes; a classify-indirect-only sweep mutation (adding 'classify-indirect' to the empty-vocabulary branch) makes the new assertion fail.","id":"c2","kind":"executable"}
