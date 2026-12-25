---
schema: 1
id: sofa-uv5fhyvzalywd35h
title: Normalize edit paths before the test/ scope exemption
type: chore
created: '2026-12-25T06:53:50Z'
author: sofa
source: null
external_ref: sofa:quality-review:9a95407417f38c378092581dca7fa51c
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: src/sofa/delivery.py:commit_edits
Observed: The visible test/ authorization branch is a raw string prefix check. `test/../src/sofa/delivery.py` satisfies `startswith("test/")` and bypasses `path_in_scope`; existing test paths can also satisfy the first clause without being new.
Expected: Every model-supplied edit path is normalized and constrained. Absolute paths, `..` components, and edits to existing/protected tests outside the task scope are refused; the test/ exemption applies only to new files.
Evidence: Observed guard: `need(path not in updates and isinstance(old, str) and isinstance(new, str) and old != new and (path_in_scope(path, scope) or path.startswith("test/")), ...)`; the second guard is `need(not guards or ((path not in current and path.startswith("test/")) or (path_in_scope(path, expanded) and path.startswith("test/"))), ...)`. The first `startswith` has no `path not in current` or `..` rejection, while `demanded_guard_at_head` separately rejects `".." in path.split("/")`, so normalization is not centralized.
Suggested change: In `commit_edits`, normalize each path with `PurePosixPath` and reject empty, absolute, or `..`-containing paths before scope evaluation. Change the test/ exception to require `path not in current` and not protected; otherwise require `path_in_scope(path, scope)` or the expanded/protected-test allowance.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a refusal unit test in tests/sofa/test_delivery.py calling `commit_edits` with `test/../src/sofa/delivery.py` and with an existing out-of-scope `test/foo.py`; assert no update is recorded. Run `python -m unittest tests.sofa.test_delivery`.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery.py
Heatmap context: component score 0.07 (status provisional, coverage 0.7539)
Heatmap revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285 (2026-12-24T22:53:15Z)
Revision: 4cba72c01d72487de21a3fdb58eae37ba5e64285

Delivery authorization for model-supplied edits uses a raw `path.startswith("test/")` exemption alongside `path_in_scope`. A candidate can submit `test/../src/...` (or an existing protected test path) and satisfy the string prefix without being in the task's declared touchpoints, bypassing the scope/protected-test boundary and letting the model alter files outside its authorization. The write is then committed as candidate evidence. Normalize POSIX paths, reject absolute paths and `..` components, and allow the `test/` exception only for genuinely new, unprotected test files.
Finding key: delivery-scope-test-prefix-traversal
