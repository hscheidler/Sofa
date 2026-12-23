---
schema: 1
id: sofa-rf4omlr6enbovo6f
title: Review-packet base-revision sources are only source-pinned, so attribution
  of a newly-exposed issue is unverified
type: chore
created: '2026-12-21T07:02:28Z'
author: sofa
source: null
external_ref: sofa:quality-review:1a8f8115cd2bc3c9dc1406c9bbef25fb
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-access-control · component delivery · component level
Location: tests/sofa/test_delivery_sources.py:DeliverySourceGuard.test_packet_asks_the_base_revision_for_diff_touched_bodies
Observed: The base-vs-head argument of the review packet's source retrieval is asserted by text presence only; the packet's actual base_sources content is never inspected.
Expected: An executed case builds the review context (or calls the packet builder) and asserts base_sources carries the base-revision text while head_sources carries the head text for the same touched path.
Evidence: The whole case is self.assertIn('context["base_sources"] = source_bodies(tree, d["base"], touched_src)', inspect.getsource(Delivery._advance)); the sibling cases only exercise files_at/source_bodies directly (test_base_body_is_read_from_the_pinned_base_commit, test_a_path_absent_from_the_revision_has_no_body). Recorded missing-assertion evidence: "the packet's base_sources content produced by _advance is never built or inspected, so a wrong argument (e.g. head instead of base) that keeps the line text fails nowhere here".
Suggested change: Factor the review-packet source assembly out of Delivery._advance into a callable helper and test it against the real two-commit fixture, asserting base and head bodies separately.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Add a case that runs Delivery._advance's source assembly against the two-commit fixture in tests/sofa/test_delivery_sources.py and asserts context['base_sources'][TOUCHED] == BASE_BODY and the head counterpart == HEAD_BODY (python -m unittest tests.sofa.test_delivery_sources -v).
Affected paths: tests/sofa/test_delivery_sources.py, src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The review packet must carry the base-revision bodies of diff-touched src files so a reviewer can tell an introduced or newly-exposed problem from a pre-existing one — attribution feeds the base-scoping step that decides which findings are in scope. The only sensor for the packet wiring asserts the literal source line that assigns context['base_sources'], and never builds the packet, so passing the head body (or the wrong tree) where the base belongs would go unnoticed, while files_at/source_bodies keep their own direct tests.
Finding key: packet-base-sources-unverified
