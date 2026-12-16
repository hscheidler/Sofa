---
schema: 1
id: sofa-wzcslhimgsahdwlh
title: File a work item adding a guard that lets the recording fake_sandbox through…
type: chore
created: '2026-12-14T12:33:49Z'
author: sofa
source: null
external_ref: sofa:review-finding:f800717af64a06038de5e4a1b966dd387c574b1992df790b95d96afc2d05fa72
links:
- type: discovered-from
  target: sofa-57c4c26944f425db28f7246802539a2e
attachments: []
---

Independently found by the review of sofa-57c4c26944f425db28f7246802539a2e (pull request #141) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py:313-316 (inspect() argv: /usr/bin/prlimit --as/--cpu/--nofile/--nproc/--fsize, --, /bin/sh, -c, command); no pinning case in the runner test inventory
scenario: A future edit of inspect()'s argv weakens or drops a resource limit (e.g. --cpu=5 or --fsize=cap+1) or the /bin/sh -c wrapper, and no test fails.
expected: A guard should pin inspect()'s fixed argv suffix so the sandbox resource guarantees (512 MB as, 5 s cpu, 64 nofile, 256 nproc, fsize cap, sh -c execution) cannot regress silently.
observed: Neither the pre-existing inventory (SandboxTmpAndInterpreterGuard pins sandbox_command's own argv, not inspect()'s suffix) nor the new InspectTmpWiringGuard asserts argv content: fake_sandbox replaces the argv prefix and fake_run ignores it, recording only timeout. The gap exists at base; this change rewrote the same lines without adding the pin.
evidence: Scan of the runner test inventory (no case naming inspect()'s prlimit suffix) plus reading of the new guard's doubles in tests/sofa/test_research.py and the argv construction in src/sofa/research.py:313-316.
suggested fix: File a work item adding a guard that lets the recording fake_sandbox through and asserts inspect()'s argv keeps the pinned prlimit flags, --fsize=cap+1 and the ['/bin/sh','-c',command] suffix.
