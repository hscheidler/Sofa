---
schema: 1
id: sofa-ctnnudw2ypnccq2t
title: Make quality scan status ownership and liveness validation reliable
type: chore
created: '2026-12-23T10:27:15Z'
author: sofa
source: null
external_ref: sofa:quality-review:658dd212d19592dc228dce2e3c475027
links:
- type: duplicates
  target: sofa-isdnjgfrgvxpi76s
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component quality · component level
Location: src/sofa/quality.py:active_scan_status
Observed: A second scan can overwrite the first scan's status record; a stale file with a recycled PID is reported as active; malformed status JSON is indistinguishable from no active scan; on non-POSIX systems recorded scans always appear dead.
Expected: Only the current owning scan is reported as active, concurrent scans do not silently overwrite one another, and stale/recycled PIDs or unreadable records are not mistaken for a live scan; unknown status is distinguishable from no scan.
Evidence: `active_scan_status` reads a single `_quality_root(repo) / SCAN_STATUS_FILE` and returns the record when `_pid_alive(value.get("pid"))` is true. `_pid_alive` rejects non-int or non-positive pids and returns False when `os.name != "posix"`; `active_scan_status` catches `QualityError` and returns None. Observation notes `scan_project` rewrites pid/message on every progress tick via `_write_json` with no lock or owner token, and the existing test only exercises one in-process scan.
Suggested change: Extend the scan status record with an owner token and started timestamp, validate those alongside the PID, and either serialize status updates or use per-scan records; return an explicit unknown status for unreadable or incompatible records.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add tests with two simulated status writers, a stale/recycled-pid record, and a malformed status file, asserting the reader reports only the current owner and preserves an unknown/error distinction; run `tests/sofa/test_quality.py::QualityScanTests.test_scan_writes_an_active_scan_status_for_status_reporting` and the new cases.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Scan status is stored in one shared `.sofa/quality/scan-status.json`, and `active_scan_status` treats any record with a live PID as the current scan. There is no owner token or lock, so concurrent on-demand and scheduled scans can overwrite each other's status, and a stale record whose PID was recycled can look live. Unreadable status JSON and non-POSIX hosts are also collapsed into 'no active scan'.
Finding key: scan-status-owner-validation
