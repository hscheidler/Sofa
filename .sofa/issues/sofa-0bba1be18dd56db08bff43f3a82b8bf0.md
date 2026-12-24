---
schema: 1
id: sofa-0bba1be18dd56db08bff43f3a82b8bf0
title: Bound review-packet source bodies before loading them into memory
type: task
created: '2026-12-23T02:23:26Z'
author: sofa
source: null
external_ref: sofa:task:sofa-0bba1be18dd56db08bff43f3a82b8bf0
links:
- type: parent-child
  target: sofa-nar4kawcwipppmue
- type: blocks
  target: sofa-rmz5enq6vavlojic
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component delivery · class level
Location: src/sofa/delivery.py:source_bodies
Observed: Full file bodies for all touched source paths are decoded without a size limit.
Expected: Per-file and total byte/char limits; truncate or skip binary/large files and leave a clear marker.
Evidence: Recorded smell: the blob-read recipe is repeated in source_bodies, commit_edits, the _advance context['sources'] comprehension, and the head_lines closure; _advance builds context['base_sources'] = source_bodies(tree, d['base'], touched_src). promote.py defines CONFLICT_SOURCE_CHAR_LIMIT = 24000 for conflict excerpts, but no equivalent bound is visible for review packet sources.
Suggested change: Add a SOURCE_CHAR_LIMIT and aggregate cap in source_bodies, return truncated text with a marker, and skip binary blobs. Add a guard test.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: tests/sofa/test_delivery_sources.py: create a repository with a multi-MB touched file, call source_bodies and Delivery._advance packet assembly, and assert the returned/context body length is capped.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

source_bodies/files_at load complete blob contents for every diff-touched src path and its base revision into memory and into the model context. No per-file or total byte cap is visible, unlike the merge-conflict path which has CONFLICT_SOURCE_CHAR_LIMIT. A task touching a large or generated file can exhaust memory or crowd out the prompt.
Finding key: delivery-source-memory-bound

Pinned intake evidence: {"expected":"Per-file and total byte/char limits; truncate or skip binary/large files and leave a clear marker.","location":"src/sofa/delivery.py:source_bodies","observed":"Full file bodies for all touched source paths are decoded without a size limit.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"source_bodies/files_at load complete blob contents for every diff-touched src path and its base revision into memory and into the model context. No per-file or total byte cap is visible, unlike the merge-conflict path which has CONFLICT_SOURCE_CHAR_LIMIT. A task touching a large or generated file can exhaust memory or crowd out the prompt.","sensor":"tests/sofa/test_delivery_sources.py: create a repository with a multi-MB touched file, call source_bodies and Delivery._advance packet assembly, and assert the returned/context body length is capped."}
