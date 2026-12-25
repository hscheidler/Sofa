---
schema: 1
id: sofa-tgkrvugtlu2g5lak
title: stopped_child forks a SIGSTOPped child and waits with no parent-side timeout
  or guaranteed reap
type: chore
created: '2026-12-21T06:38:02Z'
author: sofa
source: null
external_ref: sofa:quality-review:b0166f5c68e2c93cfc5bde1c85dbb451
links:
- type: duplicates
  target: sofa-voc5btisxq2fp2p4
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component delivery · component level
Location: tests/sofa/delivery_conformance.py:stopped_child
Observed: Process control is unbounded on the parent side and the child's failure is swallowed into an opaque fixture error.
Expected: Bounded parent wait, unconditional kill+reap, and the child's exception surfaced to the test runner.
Evidence: Helper uses os.fork, os.kill with SIGSTOP/SIGKILL and os.waitpid(pid, os.WUNTRACED); the child wraps its body in `except BaseException`, prints a traceback and `os._exit(88)`; only the child calls signal.alarm(90); the parent raises a generic RuntimeError when the child did not stop.
Suggested change: Wait with a deadline (poll waitpid with WNOHANG plus a sleep budget), kill and waitpid after every path in a finally, and have the child report its exception through a pipe or its exit status so the parent re-raises it with the traceback.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Patch stop_here() to raise in the child and assert the case fails fast with the original exception (and no leaked pid) rather than raising RuntimeError or hanging; run the suite with a global timeout to catch the unbounded wait.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

tests/sofa/delivery_conformance.py:stopped_child catches BaseException in the forked child, prints a traceback and calls os._exit(88); the parent then waits with os.waitpid(pid, os.WUNTRACED) and, if the child did not stop, raises a generic RuntimeError. Only the child sets signal.alarm(90). Scenario: the child fails or hangs before stop_here(), the parent blocks in waitpid indefinitely (no timeout) while holding a stopped or dead process; the recorded child exception is converted into a fixture-boundary failure so the real cause and its traceback are lost from the runner. Repeated kills also leave children unreaped if the assertion path short-circuits. Expected: the parent waits with a bounded timeout, SIGKILLs and reaps the child on every path (success, timeout, assertion failure), and re-raises the child's captured exception instead of a generic RuntimeError.
Finding key: conformance-child-no-timeout
