---
schema: 1
id: sofa-iiyy53i5ygksuvuz
title: Scan-status file is unauthenticated and PID liveness accepts foreign PIDs
type: chore
created: '2026-12-23T10:59:04Z'
author: sofa
source: null
external_ref: sofa:quality-review:a3649cc046ba06055229b600047be782
links:
- type: duplicates
  target: sofa-v5cdt476u6l6dyqd
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component quality · component level
Location: src/sofa/quality.py:active_scan_status/_pid_alive
Observed: Untrusted repo-writable state can forge an active scan using a foreign or recycled PID; concurrent scans overwrite a single status record without an ownership token.
Expected: Scan-status records should be bound to a scan instance and verified before being reported live; foreign or permission-denied PIDs should fail closed, and concurrent writers should not silently clobber each other.
Evidence: `active_scan_status` returns any dict loaded from `SCAN_STATUS_FILE` when `_pid_alive(value.get("pid"))` is true, and `_pid_alive` contains `except PermissionError: return True`. On POSIX, `os.kill(1, 0)` raises `PermissionError` for an unprivileged user, so `{"pid": 1}` passes as an active scan. The existing test `QualityScanTests.test_active_scan_status_ignores_dead_process_records` only covers pid 99999999 and the test process pid.
Suggested change: Write an owner token, process start time and user identity into the scan-status record under a lock; `active_scan_status` should verify the token and that the recorded process belongs to the scan, and treat `PermissionError`/unverifiable PIDs as not current.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Extend `tests/sofa/test_quality.py:QualityScanTests.test_active_scan_status_ignores_dead_process_records` with `{"pid": 1}` and assert `active_scan_status(repo) is None`; run `python -m unittest discover -s tests -p test_quality.py`.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

An actor able to write `.sofa/quality/scan-status.json` in the scanned repository can make the quality scan appear active by recording any existing PID. `_pid_alive` treats `PermissionError` as alive, so a PID owned by another user (for example PID 1) is accepted. Because `scan_project` rewrites the record on progress ticks with no owner token or lock, a spoofed or stale record can mask real scan state or cause concurrent scans to overwrite each other.
Finding key: quality-scan-status-pid-spoof
