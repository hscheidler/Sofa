---
schema: 1
id: sofa-voc5btisxq2fp2p4
title: Conformance stopped-child helper can hang or depend on host mount layout
type: chore
created: '2026-12-21T06:33:16Z'
author: sofa
source: null
external_ref: sofa:quality-review:6e1f3db80e37d8992e80149983c8919a
links:
- type: blocks
  target: sofa-fad72czkona6yerl
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: tests/sofa/delivery_conformance.py:stopped_child; PROJECT['test/unit.cpp'] mountinfo check
Observed: Process-control timing and host mount layout decide test outcome; a child hang can block the suite.
Expected: Use a deterministic stop/cleanup with a parent-side timeout, and avoid host-specific /proc mount detection or gate it explicitly.
Evidence: Recorded observation: the helper catches BaseException in the child, exits 88; parent os.waitpid(pid, os.WUNTRACED) has no timeout; the fixture reads /proc/self/mountinfo and marks failure only when a line contains /merge- and value() == 1.
Suggested change: Add a parent-side wait timeout with cleanup, and replace the /proc mountinfo check with an explicit controlled fault-injection flag.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Run the conformance test with a child that never reaches stop_here() and assert the suite fails within a bounded time; or replace the /proc dependency with controlled fault injection.
Affected paths: tests/sofa/delivery_conformance.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

stopped_child forks and uses SIGSTOP/SIGKILL with os.waitpid(pid, os.WUNTRACED); only the child sets an alarm, and the parent has no timeout. The compiled fixture also fails only when /proc/self/mountinfo contains a /merge- mount and value() == 1, tying test outcome to Linux /proc and mount naming.
Finding key: conformance-fork-mount
