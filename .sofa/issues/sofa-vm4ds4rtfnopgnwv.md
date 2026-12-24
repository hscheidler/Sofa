---
schema: 1
id: sofa-vm4ds4rtfnopgnwv
title: Bound repository enumeration and file reads before materializing them
type: chore
created: '2026-12-23T11:01:31Z'
author: sofa
source: null
external_ref: sofa:quality-review:2e45e79aa781279c7e3d437784114cf6
links:
- type: duplicates
  target: sofa-v7yj3eddzo6w4ioh
attachments: []
---

Work class: refactoring
Quality review: daily · review-security-memory-concurrency · component quality · class level
Location: src/sofa/quality.py:list_repo_files, _read_text, _chunk_files
Observed: Unbounded memory allocation proportional to repository file count and largest file size.
Expected: Enumeration and file reads are bounded/streaming: cap file count and per-file size with stat before reading, read only a bounded prefix, and count lines incrementally; skip or explicitly mark oversized files.
Evidence: list_repo_files runs `subprocess.check_output([... "ls-tree", "-r", "--name-only", "-z", "HEAD"])` and builds files by splitting the complete raw bytes buffer. Observed _read_text decides binary-ness from raw[:4096] and _chunk_files re-implements truncation after reading; no pre-read size cap is visible.
Suggested change: Add MAX_FILE_BYTES; stat before read; read at most limit + 4096 bytes; stream line counting; optionally cap list_repo_files count or use git ls-tree streaming. Propagate truncation status so coverage is accurate.
Impact: medium · Effort: m · Confidence: medium
Check/sensor: Add a unit test in tests/sofa/test_quality.py using a sparse file larger than the cap (or mocked Path.read_bytes) and assert _read_text/scan does not read the full payload and records a bounded/truncated result.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

The scanner captures the full git ls-tree output into memory and, in _read_text, reads an entire tracked file before checking binary content and truncating to a limit. A repository containing a very large owned file or huge file list can exhaust the scan worker's memory/CPU; the later MAX_SLICE_CHARS limit does not bound the initial allocation.
Finding key: quality-unbounded-file-read
