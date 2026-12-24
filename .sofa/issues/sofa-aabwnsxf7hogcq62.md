---
schema: 1
id: sofa-aabwnsxf7hogcq62
title: Add tests for scan-status liveness and unreadable-record failure modes
type: chore
created: '2026-12-23T10:48:54Z'
author: sofa
source: null
external_ref: sofa:quality-review:fd7119bcf70ec7e1c247e1f306a903f3
links:
- type: duplicates
  target: sofa-2ls6kh4cwsjqpv26
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component quality · component level
Location: src/sofa/quality.py:_pid_alive/active_scan_status
Observed: Test evidence covers the dead-PID and live-PID paths only; non-POSIX, permission-denied probe, generic OSError and malformed scan-status JSON are unverified, and a single bool/None result conflates alive, dead and unknown.
Expected: Active-scan status behavior for alive, dead and unknown liveness and for corrupt or unreadable status files is explicit and covered by tests.
Evidence: The only visible status test writes `{"pid": 99999999, "message": "stale"}` and `{"pid": os.getpid(), "message": "scanning"}`. The implementation separately handles `os.name != "posix"`, `ProcessLookupError`, `PermissionError`, generic `OSError` and `QualityError` from `_read_json`.
Suggested change: Either document and test the current platform/error semantics or return an explicit alive/dead/unknown status, then add targeted tests for non-POSIX, permission errors, generic OSError and malformed status files.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add unit tests patching `os.name`, patching `os.kill` to raise PermissionError and OSError, and writing invalid JSON to `.sofa/quality/scan-status.json`; assert the contract for `active_scan_status`. Run `python -m unittest tests.sofa.test_quality`.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The scan status implementation has several semantic branches that the visible tests do not exercise. `_pid_alive` rejects every non-POSIX host, treats PermissionError as alive and other OSError as dead; `active_scan_status` returns None both for dead PIDs and unreadable JSON. Add tests that pin these failure modes or refactor the result to distinguish alive, dead and unknown.
Finding key: scan-status-liveness-unknown-paths
