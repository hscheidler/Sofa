---
schema: 1
id: sofa-dechoawvomzpqwpj
title: Review-packet source test documents head+base pinning but only pins the base
  call
type: chore
created: '2026-12-21T06:47:31Z'
author: sofa
source: null
external_ref: sofa:quality-review:c362558a799d1b49388aeffb8cc2927a
links:
- type: duplicates
  target: sofa-rpkrv3gczixvi4h7
attachments: []
---

Work class: refactoring
Quality review: daily · review-documentation · component delivery · component level
Location: tests/sofa/test_delivery_sources.py:1 docstring and test_packet_asks_the_base_revision_for_diff_touched_bodies
Observed: Documented "retrieval pair" is half covered: the head source path has no sensor in this suite.
Expected: Coverage statement matches guards, or a case pins the head side as well (e.g. a mutant that passes d["base"] where head is required, or building context["sources"] and comparing bodies to HEAD_BODY).
Evidence: Docstring: "A review packet must carry, for every diff-touched src path, the source at head and the base-revision text ... This suite pins that retrieval pair so a broken revision walk or blob lookup fails here instead of shipping wrong bodies." The packet case body is a single assertion: self.assertIn('context["base_sources"] = source_bodies(tree, d["base"], touched_src)', inspect.getsource(Delivery._advance)). The other three cases only exercise files_at/source_bodies directly; no case checks the head-side packet field, and the packet itself is never built.
Suggested change: Add a case pinning the head-side sources (needle plus, if feasible, a built packet value), and adjust the module docstring to name exactly what is pinned.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Run python -m unittest tests.sofa.test_delivery_sources -v after mutating the head-side source lookup in Delivery._advance (e.g. swap the head revision for base in the sources comprehension); the suite stays green today.
Affected paths: tests/sofa/test_delivery_sources.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

tests/sofa/test_delivery_sources.py's docstring states the suite pins that a review packet carries, "for every diff-touched src path, the source at head and the base-revision text", resolved via files_at plus git cat-file blob. Only the base half is pinned: the packet case asserts the single source line context["base_sources"] = source_bodies(tree, d["base"], touched_src), and nothing asserts the head side (context["sources"]/the head_lines closure). The documented coverage therefore overstates the guard, and a wrong head revision or a dropped head blob lookup would pass the suite. Either extend the guard to the head half (ideally by building the packet) or state the narrower promise.
Finding key: review-packet-head-source-doc-gap
