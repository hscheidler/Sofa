---
schema: 1
id: sofa-k5bsqnj6tcns6ufn
title: Serialize or owner-token the cross-process scan-status record
type: chore
created: '2026-12-23T11:00:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:a3194f1008f15920a242ad0bd915fa3c
links:
- type: duplicates
  target: sofa-b3guhaq7vbb6em5v
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component quality · class level
Location: src/sofa/quality.py:scan_project/active_scan_status/SCAN_STATUS_FILE
Observed: Concurrent scans overwrite each other's singleton status file and any scan can appear to own the record.
Expected: A scan status record identifies one owner (scan id/pid/start time) and writes/clears are serialized or ownership-checked so concurrent scans cannot clobber or clear each other.
Evidence: SCAN_STATUS_FILE = "scan-status.json"; scan_project writes pid/message on every progress tick via _write_json; active_scan_status reads _quality_root(repo)/SCAN_STATUS_FILE from another process and returns the record based only on _pid_alive(value.get("pid")). No lock, scan id, or owner token is present in the path or write.
Suggested change: Use an advisory file lock (fcntl.flock on POSIX) or a per-scan status file plus an atomic pointer; include a random scan id and process start identity in the record; have active_scan_status accept only a live owner record and have cleanup conditional on the scan id. Add a concurrency test.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a test in tests/sofa/test_quality.py that runs two scan_project calls (or two processes) with interleaved progress and asserts the active status remains attributable and is only removed by its owner; e.g. python -m unittest tests.sofa.test_quality.QualityScanTests.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

scan_project and active_scan_status coordinate through .sofa/quality/scan-status.json without a lock or owner token. A scheduled compute worker and an on-demand CLI scan can run concurrently; each progress tick rewrites pid/message, so the later writer silently replaces the other's record and one scan can clear or misreport the other's active status. This is a shared-state race across processes.
Finding key: quality-scan-status-race
