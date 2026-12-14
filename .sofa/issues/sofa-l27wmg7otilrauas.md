---
schema: 1
id: sofa-l27wmg7otilrauas
title: 'As its own work item: label the cancellation and pause with the refusal itself…'
type: chore
created: '2026-12-13T11:54:08Z'
author: sofa
source: null
external_ref: sofa:review-finding:b1699204ea8ac912de170d7a97cc7b32465ff2dc3c85d66eabdd6b93885a6e99
links:
- type: discovered-from
  target: sofa-36e7a5970b95de0df9bcb56dff57e91c
- type: duplicates
  target: sofa-4hfm7td35koicl3l
attachments: []
---

Independently found by the review of sofa-36e7a5970b95de0df9bcb56dff57e91c (pull request #92) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/runner.py dispatch(), no-eligible-route branch, not-owned path: ledger.cancel(run, "metering unavailable: " + type(refusal).__name__) and ledger.pause("metering unavailable")
scenario: A non-owned dispatch attempt finds every configured route health-refused (provider-wide 429 or unavailable deployments); the run is cancelled and the controller pauses, and an operator reads the pause reason to decide what to do.
expected: The pause reason names the actual cause: every route was refused before inference by the provider.
observed: This branch can only reach the not-owned path with refusal being a NotDispatched (any other failure raises inside the walk), yet it writes 'metering unavailable: NotDispatched', sending the operator to metering. The same mislabel for the same situation already existed on main via the old catch-all except-block; this change preserved it verbatim while narrowing when the path triggers, so it is pre-existing and must not hold this pull request.
evidence: Diff of src/sofa/runner.py at head: the walk filters NotDispatched into `refusal`, so the else-branch refusal is always NotDispatched; the old code produced the identical label for a NotDispatched health failure on a non-owned run. Cancel-plus-pause-on-refusal semantics for non-owned runs are pre-existing and preserved.
suggested fix: As its own work item: label the cancellation and pause with the refusal itself (for example ledger.pause(str(refusal)) or 'no eligible route: provider refused') and keep the metering label for genuine non-NotDispatched metering failures.
