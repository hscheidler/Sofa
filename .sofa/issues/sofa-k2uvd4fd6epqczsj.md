---
schema: 1
id: sofa-k2uvd4fd6epqczsj
title: Quality scan-status record has no owner and is overwritten by concurrent scans
type: chore
created: '2026-12-23T10:53:55Z'
author: sofa
source: null
external_ref: sofa:quality-review:da9869e0d7d79839f3cb50477f9e5681
links:
- type: duplicates
  target: sofa-b3guhaq7vbb6em5v
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component quality · function level
Location: src/sofa/quality.py:active_scan_status / scan_project
Observed: One shared status slot per repository with no ownership identity; two scans overwrite each other's pid, and finishing/crashing one scan can erase or supersede the record of another still-running scan.
Expected: Record owner/run identity (token plus pid and process start time), ensure only the owning run updates or clears the record, and have status queries report a live scan even when stale records exist.
Evidence: active_scan_status reads `.sofa/quality/scan-status.json` and returns it only when `_pid_alive(value.get("pid"))`; the status document has no run token or process start time. Tests only cover a single scan: `test_scan_writes_an_active_scan_status_for_status_reporting` asserts pid==os.getpid() mid-scan and None afterwards. The progress path rewrites the same file without a lock/owner token.
Suggested change: Include a run token and process start time in the status document, ignore/clean records whose pid+start time is not the current live owner, clear only the caller's own record, and consider per-run status files or a lock.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a unit test that writes a dead-pid record while a live scan is in progress (or interleaves two scans with mocked progress), then asserts `active_scan_status` reports the live scan and that a finishing scan removes only its own record.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

A single scan-status.json (pid/message/revision) is shared by the on-demand CLI and the scheduled compute worker, and active_scan_status gates solely on the recorded pid. With overlapping scans, the last writer wins: if that writer exits or dies while another scan still runs, status reports no scan; a stale record can similarly mask another live scan, and pid reuse can make a stale record look live. Cleanup/ownership on failure or concurrent runs is not tracked.
Finding key: quality-scan-status-race
