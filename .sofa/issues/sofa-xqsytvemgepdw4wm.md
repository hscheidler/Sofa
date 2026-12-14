---
schema: 1
id: sofa-xqsytvemgepdw4wm
title: 'Separate item: report the refusal type for unowned all-refused cancellation…'
type: chore
created: '2026-12-13T11:54:03Z'
author: sofa
source: null
external_ref: sofa:review-finding:29e84fcdaa24ca4f9fa01b217dd7a684a541bf90092dc4db104d8553d5367ed1
links:
- type: discovered-from
  target: sofa-36e7a5970b95de0df9bcb56dff57e91c
- type: duplicates
  target: sofa-4hfm7td35koicl3l
attachments: []
---

Independently found by the review of sofa-36e7a5970b95de0df9bcb56dff57e91c (pull request #92) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/runner.py:532 (unowned no-eligible-route cancel); label convention inherited from the base health loop
scenario: An unowned dispatch finds every route health-refused (provider 429); the ledger records the cancel reason and the controller pauses.
expected: A provider refusal is reported as such, not as a metering fault.
observed: The cancel reason is 'metering unavailable: NotDispatched' and the pause 'metering unavailable'. The base code labelled any health-loop exception this way; this change carries the label into the new branch unchanged and makes the path less reachable, so it is not caused by this PR.
evidence: Removed diff lines of the base health loop show the same labels applied to any exception including NotDispatched; the new branch reuses them verbatim.
suggested fix: Separate item: report the refusal type for unowned all-refused cancellation (e.g., 'no eligible route: NotDispatched') instead of 'metering unavailable'.
