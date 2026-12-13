---
schema: 1
id: sofa-4hfm7td35koicl3l
title: 'File as its own work item: give the non-owned all-routes-refused cancel/pause
  a…'
type: chore
created: '2026-12-13T11:54:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:5af90e1831dddcfd4f66756d01768c08ffc6aec91a5b374c2d688fdfd523374e
links:
- type: discovered-from
  target: sofa-36e7a5970b95de0df9bcb56dff57e91c
attachments: []
---

Independently found by the review of sofa-36e7a5970b95de0df9bcb56dff57e91c (pull request #92) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/runner.py dispatch() no-eligible-route branch, non-owned path: ledger.cancel(run, "metering unavailable: " + type(refusal).__name__); ledger.pause("metering unavailable") (head ~536-539)
scenario: A non-owned run whose every route is refused (transient 429s) cancels the run and pauses the whole controller with the reason 'metering unavailable', sending an operator to debug the metering subsystem when the actual cause is provider refusal; base surfaced the same misleading reason under an even broader trigger (any health failure).
expected: A provider-refusal pause names the refusal (model/provider and HTTP status) so triage lands on the gateway, not on metering.
observed: The refusal is reported as metering unavailability; the message text is base-carried and only its trigger was narrowed by this change.
evidence: Removed base lines show the identical cancel/pause strings under 'except Exception' for any health failure; head reproduces them in the rewritten else-branch for the all-refused case.
suggested fix: File as its own work item: give the non-owned all-routes-refused cancel/pause a provider-refusal reason string (model/provider and status) instead of 'metering unavailable'. Must not hold this pull request.
