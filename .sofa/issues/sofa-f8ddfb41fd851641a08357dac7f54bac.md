---
schema: 1
id: sofa-f8ddfb41fd851641a08357dac7f54bac
title: Batch and memoize git blob reads instead of one `cat-file` subprocess per file
  in the review packet path
type: task
created: '2026-12-23T01:26:07Z'
author: sofa
source: null
external_ref: sofa:task:sofa-f8ddfb41fd851641a08357dac7f54bac
links:
- type: parent-child
  target: sofa-nddd7s33732lpfc7
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component delivery · function level
Location: src/sofa/delivery.py:source_bodies
Observed: Every touched source file costs a forked git process; nothing memoizes by (tree, blob) within one advance, and the implement branch re-reads head blobs that were already fetched into `context["sources"]` a few lines earlier.
Expected: One git process per packet (batched stdin), bodies memoized per revision within an advance, and one shared reader used by `source_bodies`, `commit_edits` and both `_advance` sites; the second read of the same blob becomes a dict hit.
Evidence: The recipe `subprocess.check_output(["git", "-C", tree, "cat-file", "blob", <blob>]).decode()` is repeated in `source_bodies`, in `commit_edits` (inside `if path in current:`), in `_advance`'s `context["sources"]` comprehension, and again in the `head_lines` closure of the implement branch (the latter two omit `.decode()`) — four near-identical variants of one operation, verified statically against the supplied file.
Suggested change: Factor one `blob_reader(tree, revs, oids)` helper that opens a single `git cat-file --batch` process, write all requested OIDs to stdin, and return a dict of bodies; cache it per advance (local dict passed to the step handlers) and delete the three duplicated call sites.
Impact: medium · Effort: m · Confidence: high
Check/sensor: Add a case to tests/sofa/test_delivery_sources.py that patches `subprocess.check_output` with a counting stub while building a packet over a fixture repo with ~20 touched paths and asserts a single git invocation; also compare wall time of the existing `test_base_and_head_body_of_a_diff_touched_src_file_are_retrievable` before/after.
Affected paths: src/sofa/delivery.py, tests/sofa/test_delivery_sources.py
Heatmap context: component score 27.21 (status provisional, coverage 0.7575)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The review/implement packet path reads file bodies by forking `git cat-file blob` once per path, and the same head blobs are read twice inside one advance. Workload: one advance per workflow step, with N diff-touched src files per packet; cost is N (and 2N in the implement branch) process spawns plus N decodes, growing with diff size. Replace the four copies of the recipe with one `git cat-file --batch` session (all OIDs on stdin, one parse) plus a per-advance memo keyed by (rev, oid), and let the implement branch reuse `context["sources"]` instead of a second `head_lines` closure.
Finding key: batch-git-blob-reads

Pinned intake evidence: {"expected":"One git process per packet (batched stdin), bodies memoized per revision within an advance, and one shared reader used by `source_bodies`, `commit_edits` and both `_advance` sites; the second read of the same blob becomes a dict hit.","location":"src/sofa/delivery.py:source_bodies","observed":"Every touched source file costs a forked git process; nothing memoizes by (tree, blob) within one advance, and the implement branch re-reads head blobs that were already fetched into `context[\"sources\"]` a few lines earlier.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"The review/implement packet path reads file bodies by forking `git cat-file blob` once per path, and the same head blobs are read twice inside one advance. Workload: one advance per workflow step, with N diff-touched src files per packet; cost is N (and 2N in the implement branch) process spawns plus N decodes, growing with diff size. Replace the four copies of the recipe with one `git cat-file --batch` session (all OIDs on stdin, one parse) plus a per-advance memo keyed by (rev, oid), and let the implement branch reuse `context[\"sources\"]` instead of a second `head_lines` closure.","sensor":"Add a case to tests/sofa/test_delivery_sources.py that patches `subprocess.check_output` with a counting stub while building a packet over a fixture repo with ~20 touched paths and asserts a single git invocation; also compare wall time of the existing `test_base_and_head_body_of_a_diff_touched_src_file_are_retrievable` before/after."}
