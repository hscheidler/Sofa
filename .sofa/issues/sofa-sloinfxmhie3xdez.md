---
schema: 1
id: sofa-sloinfxmhie3xdez
title: Duplicated git blob-read recipe in delivery.py
type: chore
created: '2026-12-21T06:35:10Z'
author: sofa
source: null
external_ref: sofa:quality-review:597c6965b9a8a3ba66d341815c243470
links:
- type: duplicates
  target: sofa-hkqxxfwutvpd6ehc
attachments: []
---

Work class: refactoring
Quality review: daily · review-component-design · component delivery · component level
Location: src/sofa/delivery.py:source_bodies, commit_edits, Delivery._advance, head_lines closure
Observed: Four near-identical variants of one git operation; inconsistent decoding changes whether callers get bytes or str.
Expected: One `blob_at(tree, blob) -> str` helper used by every source read.
Evidence: source_bodies and commit_edits decode the check_output result; the `context["sources"]` comprehension in _advance and the `head_lines` closure in the implement branch repeat the same command without .decode().
Suggested change: Add a single blob_at() (or source_bodies routine) that owns the git cat-file call and decoding, and route source_bodies, commit_edits, _advance and head_lines through it.
Impact: medium · Effort: s · Confidence: high
Check/sensor: grep -n 'cat-file' src/sofa/delivery.py; python -m unittest tests.sofa.test_delivery_sources
Affected paths: src/sofa/delivery.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The same `subprocess.check_output(["git", "-C", tree, "cat-file", "blob", blob]).decode()` operation is reimplemented four times with slight variations, two of which omit .decode(), so revision-body reads have inconsistent text handling and a fix must be made in several places.
Finding key: blob-read-duplication
