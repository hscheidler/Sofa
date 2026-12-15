---
schema: 1
id: sofa-f2fbd07513cd5fc54ac24cc58cd17fc8
title: Repair and finalize the SEARCH description guard
type: task
created: '2026-12-14T15:53:04Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f2fbd07513cd5fc54ac24cc58cd17fc8
links:
- type: parent-child
  target: sofa-zzwrup3sazkfkpm3
- type: validates
  target: sofa-f54df8bcd49f2da214dbae8ee2abf84e
- type: validates
  target: sofa-383b1092bce5569ddc6a6c86975b15a1
attachments: []
---

Replace the missing/red guard tests/sofa/test_research_search_description_guard.py (absent from checkout; last_check shows it read SEARCH["description"] and failed with 'SEARCH dict carries no description string; keys: function, type', so it was red for the wrong reason). Read src/sofa/research.py via `SEARCH["function"]["description"]` (src/sofa/research.py:41-50). Keep two tests: (a) description does not carry an open-only claim ('open issues' without 'closed'), (b) description names the recently-closed part of the pool (mentions 'closed' and the window phrase 'window_seconds' or 'recent'). Run c1 and c2. Expected end state: c2 red because src/sofa/research.py:43 still says 'Search the other open issues in this tracker'. Do NOT edit src/sofa/research.py. Report c2 red and the c7 failure count (2 failures) in the check-build handover.
