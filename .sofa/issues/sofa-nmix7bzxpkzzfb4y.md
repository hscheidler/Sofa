---
schema: 1
id: sofa-nmix7bzxpkzzfb4y
title: Remove the dead _read_text(limit=...) path and the _is_scannable alias of _is_owned
type: chore
created: '2026-12-23T10:40:07Z'
author: sofa
source: null
external_ref: sofa:quality-review:3ccf534cfb1c48eee1721996cac3e1fd
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:_read_text
Observed: An unused parameter carries a second, diverging truncation contract; a predicate whose name implies extra filtering is a pure alias, making the scanner's inclusion rule look stricter than ownership.
Expected: One truncation helper with one documented marker and budget, and either a real scannability policy or no alias, so callers read the actual inclusion rule.
Evidence: Smell evidence: `_read_text(repo, path, *, limit=None)` appends '\n... [truncated]' when limit is exceeded yet `_chunk_files` calls it without limit and re-implements `text[:max_chars] + "\n... [truncated]"` with its own flag; `_is_scannable(path)` is defined as `return _is_owned(path)` and used in `_scan_slices` as `scannable = [path for path in files if _is_scannable(path)]`.
Suggested change: Drop the limit parameter from _read_text (or route _chunk_files through it), keep a single named truncation marker constant, and replace `_is_scannable` with `_is_owned` at its call site or give it a distinct policy.
Impact: low · Effort: s · Confidence: high
Check/sensor: grep -n "_is_scannable\|limit=" src/sofa/quality.py and python -m unittest tests.sofa.test_quality -v.
Affected paths: src/sofa/quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

Two small API surfaces mislead callers: _read_text accepts a limit keyword that no in-file caller passes and re-implements the same '\n... [truncated]' marker that _chunk_files already appends itself with its own budget, so two truncation behaviors coexist and only one is exercised; and _is_scannable(path) is literally `return _is_owned(path)`, so readers of `scannable = [path for path in files if _is_scannable(path)]` assume a narrower filter that does not exist.
Finding key: dead-limit-param-and-scannable-alias
