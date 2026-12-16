---
schema: 1
id: sofa-smnc3ycmmikvmes5
title: 'File as its own work item: bound the drain (p.communicate(timeout=...)) and,
  if…'
type: chore
created: '2026-12-15T07:55:29Z'
author: sofa
source: null
external_ref: sofa:review-finding:0f833d0c45492e45bca13c2f5f2e118603887b8a183144d49a728f6eeb86e261
links:
- type: discovered-from
  target: sofa-141b0b574326c586eca1f053bcf362d2
- type: duplicates
  target: sofa-rvblvfblqleheoyr
attachments: []
---

Independently found by the review of sofa-141b0b574326c586eca1f053bcf362d2 (pull request #164) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/checks.py:80 (second p.communicate() in the TimeoutExpired handler); same unbounded drain pre-exists at base inside subprocess.run's POSIX timeout path
scenario: A done-criterion check command daemonizes or calls setsid() and keeps the captured stdout/stderr pipes open after the timeout fires; os.killpg cannot reach it because it left the process group.
expected: run() records exit 124 within bounded time of the timeout regardless of what the command left behind.
observed: The post-kill drain has no timeout and returns only when every pipe-write holder closes it, so an escaped holder stalls run() past the timeout indefinitely. Base behaved identically (subprocess.run's internal drain after killing the direct child) and with a larger survivor set, so this change did not introduce or worsen the hang — it narrows the trigger to session escapees.
evidence: Static trace of the head handler (checks.py:75-81) and of CPython subprocess.run's POSIX TimeoutExpired path (kill direct child, then communicate() without timeout); c1 redirects the sleeper's output to /dev/null precisely because a surviving holder would otherwise hold the drain, confirming the authors knew the boundary; no check in config/process/process.sofa.yaml (lint, mypy, full unfiltered unittest) daemonizes.
suggested fix: File as its own work item: bound the drain (p.communicate(timeout=...)) and, if that expires, close p.stdout/p.stderr before re-raising, so no pipe holder outside the killed group can extend run() past the timeout; or record the residual limit in the module docstring.
