---
schema: 1
id: sofa-fvlilrxxnwlafhvz
title: Make active_scan_status return a distinguishable result instead of one None
  for four states
type: chore
created: '2026-12-23T10:37:08Z'
author: sofa
source: null
external_ref: sofa:quality-review:7edeb3f337b32b6ffda72a6af1917088
links:
- type: duplicates
  target: sofa-2ls6kh4cwsjqpv26
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:active_scan_status
Observed: One None value covers absence, unreadable JSON, malformed payload and dead PID; a non-POSIX host silently reports no scan for a live scan; an unreadable scan-status.json is indistinguishable from no scan.
Expected: A documented contract that separates 'no record', 'record unreadable' and 'process liveness unknown', with the POSIX limitation either handled or stated on the API, and liveness expressed as alive/dead/unknown rather than a bool.
Evidence: active_scan_status: `if not path.is_file(): return None`, `except QualityError: return None`, `if not isinstance(value, dict) or not _pid_alive(value.get("pid")): return None`. _pid_alive: `if type(pid) is not int or pid <= 0 or os.name != "posix": return False`; `except PermissionError: return True`; `except OSError: return False`. test_active_scan_status_ignores_dead_process_records only covers one dead pid and one live pid.
Suggested change: Introduce a small result type or documented tri-state (e.g. missing/unknown/live with the record), return a warning field for unreadable files, document the POSIX liveness precondition, and map PermissionError/other OSError to an explicit unknown rather than True/False.
Impact: medium · Effort: s · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality -v, plus new cases: corrupt scan-status.json, non-POSIX os.name patched, PermissionError from os.kill.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

active_scan_status returns None both when no scan is recorded, when the record is unreadable/corrupt, and when the recorded process is gone; _pid_alive also collapses alive/dead/unknown into a bool that is unconditionally False on non-POSIX hosts and True on PermissionError but False on any other OSError. Callers (status reporters, the controller worker table) cannot tell 'idle' from 'status unknown', and on Windows/macOS-non-POSIX they always see 'no scan' even while scan_project is running.
Finding key: active-scan-status-conflated-none
