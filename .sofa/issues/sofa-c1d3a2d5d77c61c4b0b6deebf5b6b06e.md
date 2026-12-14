---
schema: 1
id: sofa-c1d3a2d5d77c61c4b0b6deebf5b6b06e
title: 'Acceptance: c4'
type: chore
created: '2026-12-13T15:12:14Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-c1d3a2d5d77c61c4b0b6deebf5b6b06e
links: []
attachments: []
---

{"artifact":"tests/sofa/test_research_search_filters.py (new; red before change: labels not an accepted arg)","check":"python -m unittest tests.sofa.test_research_search_filters.LabelFilter -v","expected":"labels all-of: rows holding every requested label returned, row missing one excluded; semantics match Store.list labels (src/sofa/storage.py:95)","id":"c4","kind":"executable"}
