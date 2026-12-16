---
schema: 1
id: sofa-s3n27z4u2aacmdce
title: 'File as its own item: add the same named aware-stamp refusal before decide''s…'
type: chore
created: '2026-12-16T09:42:17Z'
author: sofa
source: null
external_ref: sofa:review-finding:8ac2c945e58138a4512b52cdf67d3871d884554d440a6ecb7418dc448ad6350b
links:
- type: discovered-from
  target: sofa-ef18a0fb01660909b7d97c903fa1aa70
attachments: []
---

Independently found by the review of sofa-ef18a0fb01660909b7d97c903fa1aa70 (pull request #182) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py decide() expiry path -- its own `now >=` deadline comparison on the stored record (prior round's in-code reading; decide is main's PR #142 code, not touched by this change)
scenario: A caller invokes decide (or the controller's tick path reaches it) with a waiting record whose stored deadline is parseable but timezone-naive -- hand-edited or foreign-written; every writer in this module stamps aware isoformat, so normal operation cannot produce it.
expected: A named refusal for malformed stored data on the write path, mirroring what answer() now does at its pre-check.
observed: Not fixed by this change and not caused by it: decide's expiry comparison compares its aware now against the stored deadline without a named naive-stamp refusal, so the same bare TypeError class remains reachable there through an externally corrupted record. The previous round's confirmed-in-code evidence recorded this exposure on main's decide; this round's packet supplies no branch-vs-main diff or decide body to re-verify beyond that record, so it is carried, not re-derived.
evidence: Carried from previous_findings[47a0a6aa].evidence (confirmed-in-code, prior round's head reading: 'decide() on main carries the same comparison exposure at its own expiry check') and from the guard evidence that decide and tick use `now >=` comparisons. Not independently re-read this round: decide's body is outside the supplied diff.
suggested fix: File as its own item: add the same named aware-stamp refusal before decide's elapsed comparison (or wrap the comparison in the same named refusal) and pin it with a parseable-but-naive deadline case against the decide path; must not hold this pull request, which leaves decide byte-unchanged by design.
