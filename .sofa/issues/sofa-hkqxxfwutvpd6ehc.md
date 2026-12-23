---
schema: 1
id: sofa-hkqxxfwutvpd6ehc
title: Extract one blob-read helper instead of four near-identical git cat-file recipes
type: chore
created: '2026-12-21T06:52:05Z'
author: sofa
source: null
external_ref: sofa:quality-review:85cf3c129f46d9a7041442b60e557c61
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-readability · component delivery · file level
Location: src/sofa/delivery.py:source_bodies / commit_edits / Delivery._advance / head_lines
Observed: Four copies of one operation with divergent byte/text handling, none of which names what it is doing.
Expected: One helper such as `blob_text(tree, sha) -> str` used by all four sites, so byte/text handling is decided once.
Evidence: The recipe `subprocess.check_output(["git", "-C", tree, "cat-file", "blob", <blob>]).decode()` is repeated in source_bodies, in commit_edits (inside `if path in current:`), in the _advance `context["sources"]` comprehension, and in the `head_lines` closure in the implement branch (the latter two omit the `.decode()`).
Suggested change: Add a small module-level helper that runs `git cat-file blob` for a revision and decodes it, and call it from source_bodies, commit_edits, the context['sources'] assembly and head_lines.
Impact: medium · Effort: s · Confidence: high
Check/sensor: grep -n 'cat-file' src/sofa/delivery.py should reduce to a single definition; python -m unittest tests.sofa.test_delivery_sources (files_at/source_bodies behaviour)
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The same 'read a blob at a pinned revision' operation is written out four times, twice without the decode, so a reader must check each copy to see whether it returns bytes or text and to judge whether they really behave the same. A single named helper makes the operation recognisable and keeps the decode in one place.
Finding key: delivery-blob-read-duplication
