---
schema: 1
id: sofa-isdnjgfrgvxpi76s
title: Serialize scan-status ownership and distinguish dead, unreadable and live scans
type: chore
created: '2026-12-23T10:32:25Z'
author: sofa
source: null
external_ref: sofa:quality-review:ceec820d4744b106ce0c462a95d41e76
links:
- type: duplicates
  target: sofa-b3guhaq7vbb6em5v
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component quality · component level
Location: src/sofa/quality.py:active_scan_status/_pid_alive/scan_project
Observed: One unscoped status file per repository is overwritten by every scan progress update; PID-only liveness conflates permission errors with liveness, unreadable state with absence, and always treats non-POSIX hosts as dead.
Expected: A scan-status record identifies its owning scan (scan id/start time/owner), concurrent scans cannot clobber each other's ownership, stale records are rejected by start identity or expiry, and liveness is representable as live/dead/unknown rather than bool/None.
Evidence: Observed smell evidence for SCAN_STATUS_FILE: scan_project rewrites pid/message on every progress tick via _write_json while active_scan_status reads it from another process; there is no lock or owner token, so concurrent CLI + scheduled scans overwrite each other's record and a recycled PID can make a stale record look live. In source, _pid_alive uses `type(pid) is not int or pid <= 0 or os.name != "posix"` and maps PermissionError to True while other OSError to False; active_scan_status returns None on QualityError as well as when _pid_alive is false.
Suggested change: Add scan_id/started_at/owner to the status record, write only from the owning scan or protect the file with an exclusive lock, validate start identity and revision against pid liveness, return an explicit status enum instead of bool/None, and remove the record in a finally block.
Impact: medium · Effort: m · Confidence: high
Check/sensor: tests/sofa/test_quality.py:test_scan_writes_an_active_scan_status_for_status_reporting and test_active_scan_status_ignores_dead_process_records; extend with interleaved progress callbacks from two scans and mocked pid-reuse/unreadable status cases.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

scan_project publishes the shared .sofa/quality/scan-status.json record while active_scan_status reads it from another process. The record is keyed only by pid, written on every progress tick without a lock or owner token, and liveness is a single bool from os.kill(pid, 0). A concurrent CLI/scheduled scan overwrites the other's record; a recycled pid or permission-denied probe can make a stale scan look live; non-POSIX hosts always report every scan dead; unreadable JSON and a dead process both collapse to None. Make the record carry a scan owner/token and start identity, serialize or guard updates, and expose a tri-state liveness result so callers can distinguish absent, dead, unknown and live records.
Finding key: quality-scan-status-ownership
