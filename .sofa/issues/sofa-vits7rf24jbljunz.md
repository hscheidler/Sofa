---
schema: 1
id: sofa-vits7rf24jbljunz
title: Add a parent deadline to stopped_child and propagate child failures
type: chore
created: '2026-12-21T07:04:30Z'
author: sofa
source: null
external_ref: sofa:quality-review:46ccca99577e7a05f2314e7ddd086428
links:
- type: duplicates
  target: sofa-voc5btisxq2fp2p4
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: tests/sofa/delivery_conformance.py:stopped_child
Observed: Parent wait is unbounded; the original child exception is lost across the process boundary.
Expected: Parent-side deadline/alarm and waitpid loop with WNOHANG; carry the child exception text/exit status into the parent failure.
Evidence: Recorded smell: stopped_child catches BaseException, prints a traceback, and exits with os._exit(88); the parent wait has no timeout and raises a generic RuntimeError when the child did not stop. The helper uses os.fork, SIGSTOP/SIGKILL, and os.waitpid(pid, os.WUNTRACED).
Suggested change: Add signal.alarm or a monotonic deadline in the parent, poll waitpid with WNOHANG, kill on deadline, and propagate the child traceback via a pipe or exit-code mapping.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Run the helper test with a child that sleeps before stop_here; the test must fail within a bounded time rather than hang.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The test helper forks a child, stops/kills it, and calls os.waitpid(pid, os.WUNTRACED) with no parent timeout; only the child sets signal.alarm(90). If the child hangs before stop_here or exits without stopping, the test suite can block indefinitely; child exceptions are converted to os._exit(88) and a generic RuntimeError in the parent.
Finding key: delivery-stopped-child-timeout
