---
schema: 1
id: sofa-4yifwlnieyjpqoj2
title: Read each owned repository file once per quality scan
type: chore
created: '2026-12-23T10:55:03Z'
author: sofa
source: null
external_ref: sofa:quality-review:d622e45cd7440c3be4b1c483b8c38c0e
links:
- type: duplicates
  target: sofa-v7yj3eddzo6w4ioh
attachments: []
---

Work class: refactoring
Quality review: daily · review-performance · component quality · function level
Location: src/sofa/quality.py:_chunk_files/_scan_slices/_score_snapshot
Observed: Each scannable/owned file can be opened and decoded at least three times during one `scan_project` run, with line information recomputed in separate passes.
Expected: File content and derived metadata are read/count once into a reusable inventory, and later phases reuse that inventory rather than reopening paths.
Evidence: Recorded smell evidence: `_chunk_files` reads every file and records lines, `_scan_slices` re-reads every file for coverage `lines_total`/`lines_inspected`, and `_score_snapshot` re-reads every file again to compute `size_lines`. No shared file inventory is passed between these phases.
Suggested change: Introduce a file-inventory record built once after ownership resolution containing path, owner, text/chunk state, size, and nonblank line count. Pass that inventory to `_chunk_files`, `_scan_slices`, and `_score_snapshot`; if memory is a concern, release text after chunk construction while retaining the computed counts.
Impact: high · Effort: m · Confidence: medium
Check/sensor: Add a scan test that instruments file reads (for example wrap `_read_text`/`Path.open`) and asserts each owned path's content is read at most once during `scan_project`; run `python -m unittest tests.sofa.test_quality.QualityScanTests`.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The scan re-reads owned files across three phases: `_chunk_files` loads each file and counts lines, `_scan_slices` re-reads every file for coverage line totals, and `_score_snapshot` re-reads every file again for `size_lines`. On large repositories this multiplies file opens, decoding, and line counting for every scan, and the repeated passes also obscure which phase owns file I/O. Build a single file inventory once per scan and pass it through the chunking, scanning, and scoring phases.
Finding key: quality-scan-triple-file-reads
