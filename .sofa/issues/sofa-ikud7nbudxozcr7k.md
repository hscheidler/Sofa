---
schema: 1
id: sofa-ikud7nbudxozcr7k
title: revision_of silently maps any git probe failure to 'working-tree'
type: chore
created: '2026-12-23T10:54:17Z'
author: sofa
source: null
external_ref: sofa:quality-review:c931644a613afa88656851047b6a06ac
links: []
attachments: []
---

Work class: refactoring
Quality review: daily · review-error-handling · component quality · function level
Location: src/sofa/quality.py:revision_of
Observed: Any git failure or malformed output yields the same `"working-tree"` value as an unborn HEAD, and the stderr detail was already discarded, so callers cannot tell a successful probe from a failed one.
Expected: Use `working-tree` only for a genuinely commitless repository; for git probe failures return an explicit unknown/error result (e.g., raise QualityError or record a warning with captured stderr) so snapshot metadata is not silently misattributed.
Evidence: `rev = _git(repo, "rev-parse", "HEAD^{commit}")`; `except (OSError, subprocess.SubprocessError): pass`; non-40-hex output falls through to `return "working-tree"`. `_git` calls `subprocess.check_output(..., stderr=subprocess.DEVNULL)`. `test_scan_writes_an_active_scan_status_for_status_reporting` asserts `active["revision"] == quality.revision_of(repo)`.
Suggested change: Stop discarding stderr in _git; split revision_of into unborn-HEAD handling versus probe failure propagation, and have callers record the failure instead of writing a misleading revision string.
Impact: low · Effort: s · Confidence: medium
Check/sensor: Unit test mocking `subprocess.check_output` to raise OSError/CalledProcessError and asserting the revision failure is surfaced (QualityError or recorded warning), plus a repo with no HEAD returning the explicit no-revision marker.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

_git discards stderr and revision_of swallows OSError/SubprocessError, returning "working-tree" both for a legitimately commitless HEAD and for a failed probe (missing git binary, repo permission/corruption, unexpected output). Snapshots and scan status then record a plausible-looking revision with no error context, masking the failure.
Finding key: quality-revision-swallowed
