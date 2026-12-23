---
schema: 1
id: sofa-irn2ddkvlxfqopn6
title: The review-packet source fields are filled by four copies of the blob reader
  and are not consistently text
type: chore
created: '2026-12-21T06:42:25Z'
author: sofa
source: null
external_ref: sofa:quality-review:b07d20aff28e1a3062aea2a1f209ee54
links:
- type: duplicates
  target: sofa-hkqxxfwutvpd6ehc
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component delivery · component level
Location: src/sofa/delivery.py:source_bodies, commit_edits, Delivery._advance, head_lines
Observed: Four near-identical blob readers with two encoding behaviours feed one conceptual packet field, and no test observes the packet's actual value types.
Expected: A single blob accessor with a declared return type used everywhere, so every packet source field is decoded text and an absent path is None rather than a git error.
Evidence: `subprocess.check_output(["git", "-C", tree, "cat-file", "blob", <blob>]).decode()` appears in source_bodies and inside commit_edits' `if path in current:` branch, while _advance's context["sources"] comprehension and the `head_lines` closure use the same command without `.decode()`. tests/sofa/test_delivery_sources.py only asserts `source_bodies(repo, head, [TOUCHED])[TOUCHED] == HEAD_BODY` and pins the call site text `context["base_sources"] = source_bodies(tree, d["base"], touched_src)`; nothing asserts the type of context["sources"] or head_lines output.
Suggested change: Add a single blob_text()/path_text() helper that decodes once with a fixed encoding and returns None for missing blobs; route source_bodies, commit_edits, the context["sources"] comprehension and head_lines through it.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: New assertion in tests/sofa/test_delivery_sources.py that every value in the built packet's sources and base_sources satisfies isinstance(v, str) (and absent paths are None), plus grep showing one cat-file call site; python -m unittest tests.sofa.test_delivery_sources -v.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The review packet's sources and base_sources must carry file text at a pinned revision, but the blob-read recipe is duplicated and two copies omit .decode(), so the same file can reach the reviewer as str in base_sources and as bytes in sources. Consumers (prompt assembly, tests) have no documented type contract for these fields. Expected: one documented blob_text(tree, sha) helper returning decoded text (or None for an absent path), used by every packet field, with all packet source values guaranteed str.
Finding key: packet-source-encoding-contract
