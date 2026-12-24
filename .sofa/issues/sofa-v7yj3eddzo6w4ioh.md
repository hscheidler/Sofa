---
schema: 1
id: sofa-v7yj3eddzo6w4ioh
title: Bound file reads and stop re-reading every file across scan phases
type: chore
created: '2026-12-23T10:32:45Z'
author: sofa
source: null
external_ref: sofa:quality-review:39d009ed1e0ddf82dab183b6b6a0e5ac
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-state-resources · component quality · component level
Location: src/sofa/quality.py:_read_text/_chunk_files/_scan_slices/_score_snapshot
Observed: Large files are loaded before truncation, and each scannable file is opened/re-read multiple times during one scan.
Expected: Per-file reads are bounded during reading, and a shared file inventory is built once and reused by chunking, coverage accounting and scoring.
Evidence: Observed implementation evidence: _read_text(repo, path, *, limit=None) appends a truncation marker when limit is exceeded, yet _chunk_files calls it without limit and re-implements the same `text[:max_chars]` truncation; no caller inside the file passes limit. File text and nonblank-line counts are also recomputed in separate passes by _chunk_files, _scan_slices coverage lines_total/lines_inspected, and _score_snapshot size_lines.
Suggested change: Make _read_text enforce a byte/char limit during reading, have _chunk_files use that bounded read, and pass a shared inventory object (path, bounded text or line count, size) to coverage and scoring instead of re-reading files.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a QualityScanTests case with a file larger than MAX_SLICE_CHARS and a counting file-reader/mock; assert _read_text receives a limit and each scannable file is opened once per scan.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_read_text has a limit parameter and truncation marker, but _chunk_files calls it without a limit and re-implements truncation after the full file text is already read. Coverage accounting and scoring later re-read the same files again. MAX_SLICE_CHARS/MAX_PROMPT_FILES bound the prompt payload but not per-file read memory or total I/O. Enforce the limit during read and carry one file inventory (text/line count/size) through chunking, coverage and scoring.
Finding key: quality-bounded-file-reads
