---
schema: 1
id: sofa-4b6ca5d9c6a288fc1840efc1ea8ec020
title: Runner validates noop evidence and advances
type: task
created: '2026-12-17T12:45:04Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4b6ca5d9c6a288fc1840efc1ea8ec020
links:
- type: parent-child
  target: sofa-axnlylrzmvp7o36q
- type: blocks
  target: sofa-39569da8d02d944b81441d6bbd56ef18
attachments: []
---

src/sofa/implement.py:2181 implement branch. Empty edits require out.noop. Require impl.implement_head exists; first turn still corrects. Validate each path exists at head; excerpt resolves via line_excerpt at src/sofa/implement.py:209; absent citations via citation_gaps at src/sofa/implement.py:1572. Record impl.noop. Return check-build with no commit; head unchanged. Missing or bad evidence returns correct naming bad citation. Add C1-C3 tests in tests/sofa/test_implement.py. After: no-op advance works; empty without noop corrects; bad citation corrects; first-turn noop corrects.
