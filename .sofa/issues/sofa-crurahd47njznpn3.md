---
schema: 1
id: sofa-crurahd47njznpn3
title: Git blob reads are duplicated with inconsistent decoding
type: chore
created: '2026-12-21T06:32:27Z'
author: sofa
source: null
external_ref: sofa:quality-review:6abf08cb803d1b4bd4c31229805ab204
links:
- type: duplicates
  target: sofa-hkqxxfwutvpd6ehc
attachments: []
---

Work class: refactoring
Quality review: daily · review-behavior · component delivery · component level
Location: src/sofa/delivery.py:source_bodies / commit_edits / Delivery._advance / head_lines
Observed: Four near-identical variants of one operation, with inconsistent str/bytes handling.
Expected: A single helper should read a blob at a revision and return decoded text; all callers use it.
Evidence: Recorded observation: the blob-read recipe `subprocess.check_output(["git", "-C", tree, "cat-file", "blob", <blob>]).decode()` is repeated in source_bodies, commit_edits, _advance's context["sources"] comprehension, and the head_lines closure; the latter two omit .decode().
Suggested change: Extract one blob_at(tree, revision, path) helper that decodes to text and replace all four recipes.
Impact: medium · Effort: s · Confidence: high
Check/sensor: Unit test that source_bodies(repo, head, [TOUCHED])[TOUCHED] is str, plus a review-packet case asserting context['sources'] values are str/JSON-serializable; grep for `cat-file` and `blob` to ensure one site.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The same git cat-file blob recipe appears in source_bodies, commit_edits, _advance's context["sources"], and head_lines; the latter two omit .decode(). That can put bytes into a review-packet context that is later JSON-serialized, producing a type error or an unexpected representation, while other paths return text.
Finding key: git-blob-read-decode
