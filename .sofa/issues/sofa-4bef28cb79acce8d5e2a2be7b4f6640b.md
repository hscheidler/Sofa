---
schema: 1
id: sofa-4bef28cb79acce8d5e2a2be7b4f6640b
title: 'Final gate: lint, types, full suite, no criteria writes'
type: task
created: '2026-12-17T12:59:05Z'
author: sofa
source: null
external_ref: sofa:task:sofa-4bef28cb79acce8d5e2a2be7b4f6640b
links:
- type: parent-child
  target: sofa-c2rf5fxiqzfqv37k
- type: blocks
  target: sofa-1ef1857c66bfae51342926aae66f95f2
- type: blocks
  target: sofa-86d3d2b07523a14212af053b6ec9ad0f
attachments: []
---

Run ruff, mypy, full unfiltered unit suite; fix any new diagnostic. Confirm `git diff --stat` leaves src/sofa/planning.py done_criteria persistence untouched (planning.py:68-69, planning.py:531). No wire-format or CLI change.
