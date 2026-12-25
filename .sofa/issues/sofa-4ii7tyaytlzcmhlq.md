---
schema: 1
id: sofa-4ii7tyaytlzcmhlq
title: active_scan_status docstring overstates liveness on non-POSIX hosts
type: chore
created: '2026-12-23T10:47:09Z'
author: sofa
source: null
external_ref: sofa:quality-review:25146a9ab7b1bca84de4199fac6e7ce9
links:
- type: duplicates
  target: sofa-2ls6kh4cwsjqpv26
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component quality · component level
Location: src/sofa/quality.py:active_scan_status
Observed: Documented condition does not match behavior on non-POSIX platforms or for malformed status files.
Expected: Document the POSIX-only limitation and the distinct None cases, or return an explicit unknown/dead distinction where callers need it.
Evidence: Docstring: "The running quality scan record for status, or None when no scan process is alive." `_pid_alive` starts with `if type(pid) is not int or pid <= 0 or os.name != "posix": return False`. `active_scan_status` returns None both when JSON reading raises QualityError and when `_pid_alive` is false.
Suggested change: Clarify in the docstring that liveness probing is POSIX-only and that unreadable or malformed status files also yield None, or extend the status API to expose an unknown/error state.
Impact: low · Effort: s · Confidence: high
Check/sensor: Unit test mocking os.name to "nt" and writing a live pid into scan-status.json; active_scan_status currently returns None. Also write malformed JSON and assert the documented None behavior.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`active_scan_status` documents returning None only when no scan process is alive, but `_pid_alive` returns False whenever `os.name != "posix"` and also treats malformed/unreadable status files as None. On non-POSIX hosts a live scan is always reported as absent, and unreadable state is conflated with no live process.
Finding key: active-status-posix-doc
