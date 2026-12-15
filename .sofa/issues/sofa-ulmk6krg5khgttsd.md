---
schema: 1
id: sofa-ulmk6krg5khgttsd
title: 'File as its own work item (never part of this PR): either capture partial…'
type: chore
created: '2026-12-14T04:31:55Z'
author: sofa
source: null
external_ref: sofa:review-finding:18426695e4856af259aabbde3ef0f00aca71fd86f9e09e523aa51b0f3402e917
links:
- type: discovered-from
  target: sofa-c0465ca47568594345d8f5f8493c79b3
- type: blocks
  target: sofa-v4iojxrv64ar7rkp
attachments: []
---

Independently found by the review of sofa-c0465ca47568594345d8f5f8493c79b3 (pull request #112) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/checks.py run_criteria TimeoutExpired handler (~167-170); root cause in untouched _subprocess (~63-67)
scenario: An executed check produces output and then hangs; the timeout fires and the child is killed; a human reading the not-run record sees output '' and cannot tell whether the check wrote anything before hanging.
expected: The contract promises only status=not-run with a reason and exit 124 — that holds; the observation is diagnostics-only: a timed-out check's record cannot distinguish 'produced nothing' from 'produced output then hung'.
observed: The TimeoutExpired handler updates only exit (124) and the reason; record output stays empty. Root cause is pre-existing infrastructure: subprocess.run inside _subprocess discards partial output on POSIX timeout (TimeoutExpired.stdout is None there), and _subprocess predates this change — run_criteria inherits the loss as its first consumer of timed-out checks in this form.
evidence: Static read of the head handler and the untouched _subprocess (~63-67, reused per the task promise); C4 mutation proof covers exit-124 recording, not output; CPython subprocess.run POSIX timeout semantics from documented platform behavior, not executed here. NEW this round — divergence, genuinely not reported by the previous round.
suggested fix: File as its own work item (never part of this PR): either capture partial output at Popen level in _subprocess (communicate, preserve partial stdout on timeout) or document that timed-out records carry empty output; pin with a case.
