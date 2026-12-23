---
schema: 1
id: sofa-pildrkfnv3llhamx
title: Guard .sofa/quality/scan-status.json against concurrent scans and PID reuse
type: chore
created: '2026-12-23T10:37:28Z'
author: sofa
source: null
external_ref: sofa:quality-review:f4a4ef62a18c8fa95619e40df1224b49
links:
- type: duplicates
  target: sofa-b3guhaq7vbb6em5v
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:scan_project (SCAN_STATUS_FILE)
Observed: Two concurrent scans (CLI + scheduled) interleave writes to one record; a dead scan whose PID was reused is reported as alive; clearing the record is unconditional so a finishing scan can erase another scan's status.
Expected: A record that identifies its owner (pid plus a start token/timestamp) so a scan only clears its own entry, and a documented staleness rule so a reused PID is treated as not-live.
Evidence: active_scan_status docstring: "Both the on-demand CLI and the scheduled compute worker write this file while scan_project runs". scan_project rewrites pid/message through _write_json per progress tick; _pid_alive relies only on os.kill(pid, 0) and a pid <= 0 check; no lock file, token or timestamp is written or compared.
Suggested change: Add a run token and started_at to the record, have scan_project only clear the record when its token matches, and have active_scan_status reject records older than a documented bound; state the concurrency semantics in the module docstring.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_quality -v, plus a test that writes a scan-status.json with the current pid and an old token/timestamp and asserts active_scan_status treats it as stale.
Affected paths: src/sofa/quality.py, src/sofa/quality_scan.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

scan_project rewrites the single scan-status.json on every progress tick with pid and message, and active_scan_status only checks os.kill(pid, 0). There is no owner token, start time or locking, yet the docstring states both the on-demand CLI and the scheduled compute worker write this file. Overlapping scans overwrite each other's record, and a recycled PID makes a stale record look live, so status can describe a scan that is not the one running.
Finding key: scan-status-unowned-cross-process-record
