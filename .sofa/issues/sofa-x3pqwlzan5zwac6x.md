---
schema: 1
id: sofa-x3pqwlzan5zwac6x
title: Read push_and_open's current argv to confirm the bare lease; if confirmed,…
type: chore
created: '2026-12-15T15:42:02Z'
author: sofa
source: null
external_ref: sofa:review-finding:09fb947593ed8948f59940c901da96af9e301b74b1af4172fb12e6db657ba156
links:
- type: discovered-from
  target: sofa-6f542f2d0113e4974ec34de5585da7b0
- type: duplicates
  target: sofa-numu4qby5k3t5yvi
attachments: []
---

Independently found by the review of sofa-6f542f2d0113e4974ec34de5585da7b0 (pull request #228) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py push_and_open (exact lines unconfirmed; site reported by the verify-step handover for sofa-6f542f2d0113e4974ec34de5585da7b0)
scenario: A worker publishes a task branch through push_and_open while the remote head has moved since the local remote-tracking ref was last written: the bare --force-with-lease judges against that possibly stale tracking ref, or refuses outright where no tracking ref exists — exactly the hazard publish_branch's docstring names — instead of binding the lease to the sha ls-remote reports at publish time.
expected: Every publication site on Worker follows the one documented publication policy: query the remote head for refs/heads/<branch>, push --force-with-lease=refs/heads/<branch>:<expect>, and fail loudly via Refused without moving a ref or repairing recorded state.
observed: This change created that canonical policy on Worker.publish_branch and wired Promoter.push_branch through it, but a second ad-hoc publication site on the bare lease remains; two publication policies now coexist on the same class and will drift. The site predates this change and was already reachable and wrong on main, so it is filed as its own item and does not hold this pull request.
evidence: Verify-step handover: 'push_and_open in src/sofa/implement.py still uses bare --force-with-lease — pre-existing, outside this task's criteria, flag as follow-up if it conflicts with the helper's rationale'; it conflicts with the helper's rationale verbatim. Not confirmed in this step: the full implement.py was not supplied, only the diff.
suggested fix: Read push_and_open's current argv to confirm the bare lease; if confirmed, route it through Worker.publish_branch or give it an explicit --force-with-lease=refs/heads/<branch>:<ls-remote sha>, pinned by guard cases alongside the C2/C5 guards in tests/sofa/test_promote_publish_divergence_guard.py.
