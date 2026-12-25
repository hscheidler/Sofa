---
schema: 1
id: sofa-2ls6kh4cwsjqpv26
title: Scan status collapses corrupt/unreadable records and unknown liveness into
  'no scan running'
type: chore
created: '2026-12-23T10:53:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:b92de3ce4d9fbc78848d4f4dc18bb9c4
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component quality · function level
Location: src/sofa/quality.py:active_scan_status/_pid_alive
Observed: A corrupt status file (empty, `[]`, non-JSON, permission denied), a non-int pid, or a non-POSIX host all silently yield `active_scan_status(...) is None` with no error channel; a PermissionError is reported as definitely alive. The existing test only exercises a dead pid and a live pid.
Expected: Distinguish missing file (idle), malformed/unreadable record (surface a warning or typed error with path), and unknown liveness (alive/dead/unknown) instead of collapsing them into None/False; validate pid explicitly and handle non-POSIX deliberately.
Evidence: `try: value = _read_json(path) except QualityError: return None` in active_scan_status; `_pid_alive` has `if type(pid) is not int or pid <= 0 or os.name != "posix": return False`, `except PermissionError: return True`, `except OSError: return False`; `_read_json` raises QualityError for OSError/ValueError and non-object JSON.
Suggested change: Make the status reader distinguish missing vs corrupt/unreadable records (return or record an explicit error/warning) and make liveness tri-state (alive/dead/unknown); only return None for a genuinely absent record.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Extend `tests/sofa/test_quality.py:QualityScanTests.test_active_scan_status_ignores_dead_process_records` with malformed JSON, non-dict JSON, non-int pid, and mocked `os.kill` PermissionError/OSError cases, asserting the chosen warning/error contract instead of silent None.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

active_scan_status catches QualityError from _read_json and returns None, so a malformed or unreadable scan-status.json is reported identically to a missing file. _pid_alive further collapses non-integer pid, non-POSIX hosts and different OSError outcomes into a single bool (PermissionError -> True, all other OSError -> False). Callers cannot distinguish 'idle' from 'broken status record' or 'liveness unknown', and broken state is silently hidden.
Finding key: quality-scan-status-conflation
