---
schema: 1
id: sofa-275j2pgjvoqbnhih
title: 'Pin the stall-alarm consumer''s behavior on stall_seconds=None (disabled:
  no…'
type: chore
created: '2026-12-15T22:13:30Z'
author: sofa
source: null
external_ref: sofa:review-finding:14eb9b025b511f5ecdc48a2e2d190ff60ecdac8a71bf5bc3f80faaffed0e863f
links:
- type: discovered-from
  target: sofa-d5f8ce1c629cf82c2405df628dfb6c20
attachments: []
---

Independently found by the review of sofa-d5f8ce1c629cf82c2405df628dfb6c20 (pull request #183) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/runner.py:143-153 (stall_seconds) and :201 (bundle_for_step); consumers of bundle['stall_seconds'] (source absent from the supplied workspace)
scenario: Operator runs with stall_timeout null or absent (shipped default, config/operator.example.yaml:35-38); a delivery step is bundled with stall_seconds=None and consumed by the stall-alarm side, whose None handling no supplied source or check exercises.
expected: The stall-side consumer treats None as disabled: no stall alarm, no crash, never reads the disable value as an immediate stall (0 is never produced).
observed: Still present as filed work, restated under its original signature: the runner value is a well-defined executed named unit, but the delivered consumer source is absent from the supplied workspace, so no check in this tree can pin its None tolerance; the implementer filed it as its own follow-up with evidence src/sofa/runner.py:143-153 and config/operator.example.yaml:35. Pre-existing code this change did not write; base behavior for the same config was at least as undefined.
evidence: RunnerStallSecondsTest-equivalent green in the 1177/1177 suite; no consumer file in the supplied diff or runner inventory; implementer response 9094d445 records the filing.
suggested fix: Pin the stall-alarm consumer's behavior on stall_seconds=None (disabled: no alarm, no crash, no immediate stall) once its source is available in a workspace; reuse the evidence src/sofa/runner.py:143-153 and config/operator.example.yaml:35.
