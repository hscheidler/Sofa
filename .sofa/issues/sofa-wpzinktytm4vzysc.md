---
schema: 1
id: sofa-wpzinktytm4vzysc
title: 'File a follow-up work item: add a check-build case (or a guard_gaps proof-state…'
type: chore
created: '2026-12-16T02:32:40Z'
author: sofa
source: null
external_ref: sofa:review-finding:acf7ba642de1fcd30ba5833fc9268e39db0cf91fd46de0b52f888138f67388a5
links:
- type: discovered-from
  target: sofa-47f35aeb199151639752103425f57bb8
- type: duplicates
  target: sofa-wplk5wfhevr746dg
attachments: []
---

Independently found by the review of sofa-47f35aeb199151639752103425f57bb8 (pull request #179) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py prove_guards record routing and guard_gaps proven-set predicate (guard_gaps counts any proof record carrying the criterion id, without a proof-state filter)
scenario: A guard proof record with proof='rejected' and a reason other than stale-old (e.g. did-not-apply) reaches the check-build branch inside the proofs list instead of the rejections list; guard_gaps then counts its criterion as proven and the round routes to verify-done with a proof that did not actually run its mutation.
expected: The change's own stated invariant — a criterion is covered only by a proof record that actually ran, and guard_proofs holds no rejected record — holds for every rejection reason, pinned by a case that drives check-build with a non-stale-old rejection.
observed: The invariant is established only for stale-old: the C4 case asserts guard_proofs holds no rejected record and guard_rejections is populated for reason stale-old; no supplied test drives check-build with another rejection reason, and prove_guards' three-arg routing for those reasons is not visible in the diff, so whether the hole is reachable is unestablished. Pre-change behavior silently accepted every rejected record in proofs, so the residual hole is unchanged by this diff, which strictly improves the neighborhood.
evidence: C4 test and guard proof (stale-old only); StepTests.test_a_stale_rejected_mutation_blocks_check_build_back_to_protection exercises proof_failures/proof_needs_protection on fabricated dicts, not the check-build routing; guard_gaps source at head shows no proof-state filter; suite 870/870 green contains no case for a non-stale-old rejection.
suggested fix: File a follow-up work item: add a check-build case (or a guard_gaps proof-state filter) pinning that a rejected record with any reason lands in guard_rejections, never in guard_proofs; never hold this pull request on it.
