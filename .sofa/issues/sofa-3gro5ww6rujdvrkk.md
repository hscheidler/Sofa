---
schema: 1
id: sofa-3gro5ww6rujdvrkk
title: Acceptance identity bindings are guarded only by source text, never executed
type: chore
created: '2026-12-21T07:01:37Z'
author: sofa
source: null
external_ref: sofa:quality-review:d8f36d274585b60477beefdb38b73a51
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: tests/sofa/test_delivery_accept_receipts.py:CandidateNeedBinding.test_candidate_need_binds_the_stored_verification_to_this_head
Observed: The candidate/head identity binding at acceptance has no executed negative test; its only sensor is the presence of source text.
Expected: Each refusal is executed at least once: stored verification made against another head, criterion records bound to another head, and the unbound-receipt equality refusing a reply that carries extra state. Source-needle cases may remain as belt-and-braces.
Evidence: accept_text() = re.sub(r"\s+", " ", inspect.getsource(Delivery.accept)); assertions use self.assertIn('d["verification"]["head"] == head', text) and self.assertIn('check_verification(d["verification"], criteria(m["done_criteria"])', text). AcceptBehaviour._accept always sets criterion_records={"head": self.HEAD, ...} and varies only the exit code, so no case exercises a mismatched records head; AcceptWiring.test_mismatched_record_head_refuses likewise asserts only 'records.get("head") == head' in source.
Suggested change: Extend the acceptance behaviour fixture to parameterise the stored verification head, the criterion records head and the receipt payload, asserting the refusal for each mismatch; keep the source needles as an additional guard.
Impact: high · Effort: s · Confidence: high
Check/sensor: Add cases to tests/sofa/test_delivery_records.py AcceptBehaviour that build the same fixture with records head 'b'*40 and assert Refused with the 'missing independent verification' message, and one that adds an extra key to the receipt reply and asserts refusal (python -m unittest tests.sofa.test_delivery_records tests.sofa.test_delivery_accept_receipts -v).
Affected paths: tests/sofa/test_delivery_accept_receipts.py, tests/sofa/test_delivery_records.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The two clauses that keep Delivery.accept from advancing the experiment ref to an unverified or differently-revisioned candidate — stored verification head == head, and criterion records head == the head being accepted — are only pinned by inspect.getsource needles. The executed behaviour tests always set criterion_records head to the acceptance head, so the refusal path is never observed. A behavioural regression that keeps the line but changes what it compares (worktree HEAD instead of the candidate head, records head compared against the worktree, or the record gate skipped when records are empty) stays green.
Finding key: accept-head-binding-unexecuted
