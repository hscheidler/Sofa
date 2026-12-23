---
schema: 1
id: sofa-sjrg5gtpfyexhuia
title: stopped_child converts child failures into a generic RuntimeError and can block
  forever
type: chore
created: '2026-12-21T06:54:56Z'
author: sofa
source: null
external_ref: sofa:quality-review:8bf3888fcdd4a7ace44c60043fb23572
links:
- type: duplicates
  target: sofa-voc5btisxq2fp2p4
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component delivery · function level
Location: tests/sofa/delivery_conformance.py:stopped_child
Observed: Original failure context is dropped at the process boundary; no bounded wait exists on the parent side, so a child that never reaches the stop point blocks the test indefinitely.
Expected: The child's exception is carried back (pipe or file, then re-raised with traceback) and the parent's wait is a timed loop that kills the child and fails with an explicit timeout diagnosis.
Evidence: Recorded observations: "The helper catches `BaseException` in the forked child, prints a traceback, and exits with `os._exit(88)`. The parent only raises a generic `RuntimeError` when the child did not stop" and "The helper uses `os.fork`, `SIGSTOP`/`SIGKILL`, and `os.waitpid(pid, os.WUNTRACED)`. Only the child sets `signal.alarm(90)`; the parent wait has no timeout."
Suggested change: Write the child's traceback to an inherited pipe/file and re-raise it in the parent after waitpid; replace the single WUNTRACED wait with a deadline loop that SIGKILLs and reports the timeout.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Raise an exception in the child before `stop_here()` and run `python -m unittest tests.sofa.delivery_conformance.ReviewResumeAfterKill -v`; the failure must name the original exception (today: generic RuntimeError), and a deliberately hanging child must fail within a bounded time instead of blocking.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The fork-based replay fixture loses the failing error and has no parent-side timeout. The child swallows BaseException, prints a traceback and exits 88; the parent only raises a generic RuntimeError, so a production defect inside the child surfaces as a fixture-boundary failure with no original exception or traceback attached to the test result. Because only the child sets `signal.alarm(90)` and the parent's `waitpid(pid, os.WUNTRACED)` has no deadline, a child that hangs or stops before `stop_here()` leaves the suite blocked, turning an error-path regression into an unbounded hang for the whole run.
Finding key: stopped-child-error-propagation
