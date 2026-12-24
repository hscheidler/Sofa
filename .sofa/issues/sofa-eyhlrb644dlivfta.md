---
schema: 1
id: sofa-eyhlrb644dlivfta
title: Classify/clean dependency loaded locally in retire_local_attempt
type: chore
created: '2026-12-24T06:38:42Z'
author: sofa
source: null
external_ref: sofa:quality-review:569b6663ae0dfa37da81862eb08de786
links:
- type: duplicates
  target: sofa-lyeg3qih2nowkfeb
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component ledger · function level
Location: src/diwan/__init__.py:Ledger.retire_local_attempt
Observed: The ledger imports external failure handling during a state transition and processes transcript data.
Expected: Explicit, stable dependency or interface for failure classification with defined handling of untrusted text.
Evidence: Smell: function-local `from sofa.failure import classify, clean, read_worker_error` inside a ledger method, with comment that it keeps the failure contract out of the ledger's import graph.
Suggested change: Move classification behind an injected collaborator or documented interface and validate/truncate untrusted transcript text at that boundary.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Run existing wedge sweep tests plus a test patching sofa.failure to raise and asserting controlled behavior.
Affected paths: src/diwan/__init__.py, src/sofa/failure.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Function-local import from sofa.failure means untrusted worker error/transcript text is classified using a boundary not declared in ledger dependencies, and any import failure surfaces at runtime during retirement.
Finding key: ledger-local-sofa-failure-import
