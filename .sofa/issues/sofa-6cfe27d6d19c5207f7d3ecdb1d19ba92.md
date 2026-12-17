---
schema: 1
id: sofa-6cfe27d6d19c5207f7d3ecdb1d19ba92
title: Pin closed_within_seconds and empty-filter messages, prove drift detection
type: task
created: '2026-12-15T12:59:46Z'
author: sofa
source: null
external_ref: sofa:task:sofa-6cfe27d6d19c5207f7d3ecdb1d19ba92
links:
- type: parent-child
  target: sofa-jahcrdimdgs4rw5k
- type: blocks
  target: sofa-7457b0c2782e218f4c3d6011ea5ca483
attachments: []
---

In tests/sofa/test_research_refusal.py add one case passing `closed_within_seconds` -1 and 1.5 (invalid), exact-literal message assertion. Add one case passing blank query with no path/labels/closed/closed_within_seconds, exact-literal message assertion. Then mutation check: temporarily change literal at src/sofa/research.py:89 to a divergent string, run the refusal test file, confirm red, revert with `git checkout -- src/sofa/research.py`. Run full unfiltered suite. Must hold: 3 existing pins + envelope case green and byte-unchanged; working tree has no mutation left; ruff and mypy clean.
