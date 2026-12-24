---
schema: 1
id: sofa-nmsrhdktyeapmvz5
title: Make scan-status coordination resistant to stale and concurrent records
type: chore
created: '2026-12-23T10:35:35Z'
author: sofa
source: null
external_ref: sofa:quality-review:3b376f721710522be41b3b2ada0d547a
links:
- type: duplicates
  target: sofa-b3guhaq7vbb6em5v
attachments: []
---

Work class: refactoring
Quality review: daily · review-data-durability · component quality · class level
Location: src/sofa/quality.py:active_scan_status / _pid_alive
Observed: A corrupt/unreadable status file is indistinguishable from no active scan; a crashed scan whose PID is later reused can appear active indefinitely; concurrent scans overwrite each other's pid/message without ownership; and every scan appears dead on non-POSIX hosts.
Expected: Status records include a scan id/start timestamp and are validated; corrupt or stale records are reported/expired rather than silently treated as no scan; only the owning scan clears its record; concurrent writers are prevented from clobbering status.
Evidence: `active_scan_status` catches `QualityError` from `_read_json` and returns `None`, then accepts a record solely when `_pid_alive(value.get("pid"))` is true. `_pid_alive` uses only `os.kill(pid, 0)` and returns `False` whenever `os.name != "posix"`; the module docstring states both the on-demand CLI and scheduled worker write this file, and `scan_project` rewrites pid/message on every progress tick.
Suggested change: Add `scan_id`, `started_at` and a validation/schema check to `scan-status.json`; treat read failures explicitly, expire records past a timeout, clear only matching scan ids, and serialize scans with a repo lock or lease.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Tests with a malformed status file, a live current PID plus stale start timestamp, and two overlapping scans; assert corrupt state is distinguishable, stale records expire, and each scan clears only its own scan id.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The scan-status file is shared durable state between on-demand CLI scans and scheduled compute workers, but it has no owner/generation token, no staleness bound and conflates corrupt records with 'no scan'. PID-only liveness also misclassifies repeated PIDs and non-POSIX hosts.
Finding key: quality-scan-status-stale-ownership
