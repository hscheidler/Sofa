---
schema: 1
id: sofa-hvok4yaplgap6dqy
title: 'As its own work item, not part of this pull request: wrap the subprocess.run…'
type: chore
created: '2026-12-14T16:14:05Z'
author: sofa
source: null
external_ref: sofa:review-finding:37d9b9b73970176a3638aa00c4f5a3d2150cf0efbfd30a6e9d9f37589765e11b
links:
- type: discovered-from
  target: sofa-aafae29a01b09e2a3e62a901e02c5948
attachments: []
---

Independently found by the review of sofa-aafae29a01b09e2a3e62a901e02c5948 (pull request #147) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py check_sandbox subprocess.run call (pattern present at base f8a4a0a5 in the removed lines; unchanged at head research.py:208-237)
scenario: A probe's sandbox hangs (bwrap deadlock, stale mount) so subprocess.run raises TimeoutExpired after timeout=5, or the configured bwrap binary is absent so subprocess.run raises FileNotFoundError, instead of returning a returncode.
expected: Per check_sandbox's own error contract and C6, every sandbox failure surfaces as diwan Refused naming the probed component, so callers that catch Refused present one consistent operator message.
observed: TimeoutExpired and FileNotFoundError propagate as raw exceptions; the base code (visible in the diff's removed lines) already used timeout=5 with no conversion, so the escape predates this change. The head change runs three probes instead of one and adds a host-side TemporaryDirectory whose creation failure would escape the same way, widening exposure of the unconverted pattern without changing the error type callers can expect. Failure stays loud; only the diagnostics degrade.
evidence: Base and head check_sandbox in the diff: subprocess.run(..., timeout=5) with no try/except on either side; the guard set contains no timeout or spawn-failure case; the runner's unverified list confirms no live check_sandbox execution. Whether health and check_research catch non-Refused exceptions was not readable in this step's inputs (recorded as the missing check).
suggested fix: As its own work item, not part of this pull request: wrap the subprocess.run calls (and the TemporaryDirectory creation) to convert TimeoutExpired/OSError into Refused naming the probe that hung or failed to spawn, add a guard case forcing a timeout, and first record the check of how the health and check_research callers handle non-Refused exceptions from check_sandbox.
