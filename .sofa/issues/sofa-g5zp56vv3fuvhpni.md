---
schema: 1
id: sofa-g5zp56vv3fuvhpni
title: Bound file and JSON sizes before loading quality scan inputs
type: chore
created: '2026-12-23T10:57:13Z'
author: sofa
source: null
external_ref: sofa:quality-review:7eed7c642cd99d505c6b9ec1c7b980c5
links:
- type: duplicates
  target: sofa-vm4ds4rtfnopgnwv
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-input-handling · component quality · function level
Location: src/sofa/quality.py:_read_text/_chunk_files/_read_json
Observed: A single very large tracked file, a symlink to a large pseudo-file, or an oversized `components.json`/snapshot JSON is fully loaded into memory before `MAX_SLICE_CHARS`, `MAX_PROMPT_FILES`, or error handling can limit it.
Expected: File and JSON inputs are checked with `stat()`/bounded reads against explicit maximum sizes before decoding; oversized inputs are skipped or reported as controlled scan errors.
Evidence: `_read_text(repo, path, *, limit=None)` has an optional truncation limit, but the observed `_chunk_files` call passes no limit and re-applies truncation after reading (`text[:max_chars] + ...`). `_read_json` calls `Path(path).read_text(encoding="utf-8")` directly, with no stat or maximum-size check; the binary check `raw[:4096]` occurs only after the full read.
Suggested change: Add explicit `MAX_FILE_BYTES`/`MAX_JSON_BYTES` constants, stat files before opening, use a bounded `read(max_bytes + 1)` to detect oversize, and pass that limit consistently through `_read_text`/`_chunk_files` and `_read_json`.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: Add a test creating a large tracked file (or sparse file) and an oversized state JSON, run the scan path, and assert it fails or skips within the configured bound instead of reading the whole file; run `python -m unittest tests.sofa.test_quality`.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The scanner reads tracked repository files and state JSON before applying output-size limits. A malicious or accidental oversized file or JSON document can consume large memory or stall the scan worker before truncation/prompt limits take effect. Inputs should be size-checked before reading.
Finding key: quality-unbounded-input-read
