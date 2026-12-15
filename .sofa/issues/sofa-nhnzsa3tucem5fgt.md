---
schema: 1
id: sofa-nhnzsa3tucem5fgt
title: Review carries its whole finding set into the next request; prune it to stop
  timeouts
type: chore
created: '2026-12-14T16:49:01Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Review carries its whole finding set into the next request; prune it to stop timeouts

## Observed

`Promoter.review` builds the next review's context with
`previous_findings=(impl["adversarial_review"]).get("findings", {})` - the entire stored finding set, not the
still-open subset:

- `sofa-ce7875cda` ("Progress-aware waste accounting", band l): `impl.adversarial_review.findings` holds **174**
  findings - **125 addressed**, 45 follow-up, **4 open** - and every one is serialized into each perspective's
  request. Its `validate-and-merge.adversarial-review` has now timed out ~20 times (`TimeoutError: timed out`,
  e.g. step-wluaoyhm / step-mmlvx-I) and it held for inspection twice.

The addressed and follow-up findings need no action this round (the contract only asks the reviewer to match the
findings it still sees to their original signature), so 96% of that payload is dead weight that pushes the
request past what the verifier route answers within the step deadline.

## Expected

Carry the previous round's findings that still matter - the open set (and a bounded window of recently addressed
ones so a reviewer does not re-open a just-resolved finding as new) - not the full history. A review whose open
set is 4 must not send 174 finding records.

## Acceptance

A review re-entered with a stored finding set of N, mostly addressed, sends a request bounded by the open set (or
a fixed cap); `previous_findings` no longer grows with the addressed/follow-up history, and a body-sized review
context no longer times out. Guard: a fixture with many addressed findings sends only the open ones.
