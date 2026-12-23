---
schema: 1
id: sofa-v5cdt476u6l6dyqd
title: Bind scan liveness to a process identity, not a reusable PID
type: chore
created: '2026-12-23T11:01:09Z'
author: sofa
source: null
external_ref: sofa:quality-review:072eeba30420d5a0356379e0225e30df
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component quality · class level
Location: src/sofa/quality.py:_pid_alive, active_scan_status
Observed: A recycled PID makes a stale record look live; liveness is a platform-dependent bool that cannot represent alive/dead/unknown.
Expected: Liveness is tied to the recorded scan's identity (process start time/boot id or held lock) and dead/unknown are distinguishable; invalid pid types are rejected consistently.
Evidence: _pid_alive starts with `if type(pid) is not int or pid <= 0 or os.name != "posix": return False`, then `os.kill(pid, 0)`, mapping ProcessLookupError to False, PermissionError to True and other OSError to False. active_scan_status returns None both when _read_json raises QualityError and when _pid_alive(value.get("pid")) is false.
Suggested change: Record a scan owner token (e.g., Linux /proc/<pid>/stat start time or a lockfile held by the scanner) and compare it in active_scan_status; make _pid_alive return an enum/optional and use isinstance(pid, int); optionally hold flock on the status file while scanning.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Unit test in tests/sofa/test_quality.py with a status record containing a mismatched process-start token (or mocked os.kill returning 0 for a recycled pid) and assert active_scan_status returns None; also test malformed status JSON vs dead pid produce distinct outcomes.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_pid_alive(pid) uses os.kill(pid, 0) alone. A stale scan-status record from a crashed scan becomes 'active' again if the OS recycles its PID. The API also returns False for non-POSIX and int subclasses, and treats PermissionError as alive while other OSError as dead; active_scan_status conflates unreadable JSON with no live scan. This is a TOCTOU/liveness false-positive and a misuse-prone interface.
Finding key: quality-pid-liveness-reuse
