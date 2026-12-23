---
schema: 1
id: sofa-ysqmqxwvmcmo5a3u
title: Bound and report failures from forked stopped_child
type: chore
created: '2026-12-21T06:49:47Z'
author: sofa
source: null
external_ref: sofa:quality-review:8864e7922e466be6f9b899aecdfb9d94
links:
- type: duplicates
  target: sofa-sjrg5gtpfyexhuia
attachments: []
---

Work class: refactoring
Quality review: daily · review-test-evidence · component delivery · component level
Location: tests/sofa/delivery_conformance.py:stopped_child
Observed: A child exception becomes a generic parent `RuntimeError`, and a child that hangs or exits before `stop_here()` can block the test indefinitely or fail on process-control timing.
Expected: The parent waits with a bounded timeout and propagates the child's original traceback or exception; process-control failures are distinguished from production behavior.
Evidence: The helper catches `BaseException` in the child, prints a traceback and calls `os._exit(88)`; the parent waits with `os.waitpid(pid, os.WUNTRACED)` and has no timeout, while only the child sets `signal.alarm(90)`.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add cases: child raises before stopping -> test fails with that exception; child never stops -> test times out. A subprocess or pipe implementation can make both deterministic.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The forked process-control helper can hang the suite and converts child exceptions into a generic fixture failure. This makes review-resume evidence depend on process-control timing rather than the behavior under test.
Finding key: stopped-child-fork
