---
schema: 1
id: sofa-yryvonmol3xwikif
title: Make scan-status coordination lock-safe and distinguish dead, unreadable and
  unknown liveness
type: chore
created: '2026-12-23T10:30:33Z'
author: sofa
source: null
external_ref: sofa:quality-review:5200069b96aec864c1eefead2c8df8bd
links:
- type: duplicates
  target: sofa-b3guhaq7vbb6em5v
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component quality · component level
Location: src/sofa/quality.py:active_scan_status,_pid_alive,SCAN_STATUS_FILE
Observed: Status is a best-effort shared JSON file with ambiguous liveness and no ownership/concurrency control.
Expected: Scan status records are protected with an atomic write/owner token or lock, and a status result distinguishes alive/dead/unknown so callers do not treat unreadable or unsupported-platform records as dead.
Evidence: Visible source: `_pid_alive` checks `type(pid) is not int or pid <= 0 or os.name != 'posix'`, catches ProcessLookupError/PermissionError/OSError; `active_scan_status` catches QualityError and returns None, then returns None when pid is not alive; `scan_project` writes pid/message through `_write_json` on progress updates.
Suggested change: Introduce an explicit status enum and a locked/owner-token record (or atomic compare-and-write); keep platform unsupported and unreadable-JSON outcomes distinct from dead PID.
Impact: medium · Effort: m · Confidence: high
Check/sensor: python -m unittest tests.sofa.test_quality.QualityScanTests.test_scan_writes_an_active_scan_status_for_status_reporting tests.sofa.test_quality.QualityScanTests.test_active_scan_status_ignores_dead_process_records; add tests for unreadable record and concurrent scan record ownership.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

scan_project rewrites .sofa/quality/scan-status.json on every progress tick via _write_json, while active_scan_status reads it from another process; there is no lock or owner token, so concurrent CLI and scheduled scans overwrite each other's record and a recycled PID can make a stale record look live. _pid_alive returns False for int subclasses and every non-POSIX host, maps PermissionError to True and other OSError to False, and active_scan_status returns None both for dead process and unreadable JSON, so callers cannot distinguish dead from unknown.
Finding key: scan-status-liveness-concurrency
