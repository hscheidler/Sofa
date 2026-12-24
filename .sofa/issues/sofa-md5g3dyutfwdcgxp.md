---
schema: 1
id: sofa-md5g3dyutfwdcgxp
title: Keep failure-text classification out of the ledger
type: chore
created: '2026-12-24T06:13:23Z'
author: sofa
source: null
external_ref: sofa:quality-review:ba02918343f803d737681ee116c2f713
links:
- type: duplicates
  target: sofa-eyhlrb644dlivfta
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component ledger · component level
Location: src/diwan/__init__.py:Ledger.retire_local_attempt
Observed: Ledger owns failure classification policy and depends on a higher layer through a deferred import.
Expected: Ledger accepts prepared error metadata and owns only persistence; failure classification lives in one failure-policy module.
Evidence: Function-local `from sofa.failure import classify, clean, read_worker_error`; the method reads the pin's step_log transcript, applies the ordering rule 'caller error, else worker last error line, else row error, else interrupted', manufactures error_class values and trims text to MAX_ERROR_CHARS.
Suggested change: Extract transcript reading and classification to the caller (controller/runner) or sofa.failure, change retire_local_attempt to take pre-classified error and error_class, and remove the local import.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Source check that diwan has no import of sofa; tests for failure classification moved to the failure module and retirement tests pass caller-supplied error/error_class.
Affected paths: src/diwan/__init__.py
Heatmap context: component score 33.77 (status provisional, coverage 1.0)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

retire_local_attempt performs a function-local import of sofa.failure and re-implements error ordering and classification policy over another component's data. The ledger is a low-level storage component; reaching upward into sofa at call time hides a dependency and adds a second owner for failure policy. Move transcript reading and classification to the caller or a failure module and pass already-cleaned error/error_class values into retirement.
Finding key: ledger-failure-policy-leak
