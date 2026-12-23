---
schema: 1
id: sofa-rb76bez6opwnfhzx
title: Make active_scan_status distinguish absent, corrupt, and stale records
type: chore
created: '2026-12-23T10:43:48Z'
author: sofa
source: null
external_ref: sofa:quality-review:715a42d4a31d011f12dda7a6be1d8952
links:
- type: duplicates
  target: sofa-2ls6kh4cwsjqpv26
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-consumer-fit · component quality · component level
Location: src/sofa/quality.py:_pid_alive/active_scan_status
Observed: Consumers polling status cannot distinguish no scan from corrupt status or unsupported platform, and can see false positives from a recycled/unrelated PID.
Expected: Return an explicit inactive/active/unknown/corrupt outcome (or raise on corrupt records), include an owner/start-time token to validate liveness, and document platform behavior.
Evidence: `_pid_alive` returns False when `type(pid) is not int or pid <= 0 or os.name != "posix"` and otherwise only calls `os.kill(pid,0)`; `active_scan_status` returns None both when the file is missing and when `_read_json` raises QualityError.
Suggested change: Add a scan id/start timestamp or lock file to the status record, validate it before reporting active, and return a small result object/enum that distinguishes absent, corrupt, stale, unsupported, and active.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Status test writing malformed JSON or a live unrelated PID should assert `unknown`/`corrupt`/`stale`, not None or active; run under mocked non-POSIX and assert documented result.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The status API reduces all failure modes to None and relies on PID-only liveness. Corrupt/unreadable status files look like no scan, non-POSIX hosts always look inactive, and PID reuse can make a stale record look active.
Finding key: quality-active-status-record-fidelity
