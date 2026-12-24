---
schema: 1
id: sofa-917faa581bf4859faab9c086dffbc8e5
title: Reject naive datetimes in `now`/`_utc` instead of silently using host local
  time
type: task
created: '2026-12-23T18:55:47Z'
author: sofa
source: null
external_ref: sofa:task:sofa-917faa581bf4859faab9c086dffbc8e5
links:
- type: parent-child
  target: sofa-vh2s34jc3u2jwfio
attachments: []
---

Work class: refactoring
Quality review: daily · review-api-contract · component quality · component level
Location: src/sofa/quality.py:_utc
Observed: A naive datetime argument is silently reinterpreted in local time; the accepted input types and units (float epoch seconds, aware vs naive datetime) are undocumented and unvalidated.
Expected: An explicit contract for `now` (aware UTC datetimes and epoch seconds only) with naive datetimes rejected as QualityError, so generated_at and history ordering are host-independent.
Evidence: _utc: `if now is None: return datetime.now(timezone.utc)`, `if isinstance(now, datetime): return now.astimezone(timezone.utc)`, `return datetime.fromtimestamp(float(now), timezone.utc)`. Tests pass raw epoch literals: `quality.scan_project(repo, now=1_700_000_000, ...)`, `now=1_700_000_000`, and review-schedule tests use 1_700_000_100/1_700_000_200/1_700_001_000.
Suggested change: In _utc, raise QualityError when `now` is a datetime with tzinfo None; document the accepted types/units in the docstring of scan_project and related entry points.
Impact: medium · Effort: s · Confidence: medium
Check/sensor: python -m unittest tests.sofa.test_quality -v, plus a test asserting scan_project(repo, now=datetime(2026,1,1)) raises QualityError and scan_project(repo, now=datetime(2026,1,1,tzinfo=timezone.utc)) records 2026-01-01T00:00:00Z.
Affected paths: src/sofa/quality.py, tests/sofa/test_quality.py
Heatmap context: component score 31.74 (status provisional, coverage 0.3889)
Heatmap revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933 (2026-12-20T02:57:34Z)
Revision: f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933

`now` is polymorphic (None, datetime, number-as-epoch-seconds) and `_utc` calls `now.astimezone(timezone.utc)` on any datetime. For a naive datetime that interprets the value in the host's local zone, so `scan_project(repo, now=datetime(2026, 1, 1))` produces different generated_at values depending on the machine's TZ, and those timestamps drive snapshot ordering and previous-snapshot selection. Tests mask this by passing raw epoch integers.
Finding key: now-naive-datetime-local-tz

Pinned intake evidence: {"expected":"An explicit contract for `now` (aware UTC datetimes and epoch seconds only) with naive datetimes rejected as QualityError, so generated_at and history ordering are host-independent.","location":"src/sofa/quality.py:_utc","observed":"A naive datetime argument is silently reinterpreted in local time; the accepted input types and units (float epoch seconds, aware vs naive datetime) are undocumented and unvalidated.","revision":"f80fa52cec3b8723ec93fc9c8fe15d2e8ec85933","scenario":"`now` is polymorphic (None, datetime, number-as-epoch-seconds) and `_utc` calls `now.astimezone(timezone.utc)` on any datetime. For a naive datetime that interprets the value in the host's local zone, so `scan_project(repo, now=datetime(2026, 1, 1))` produces different generated_at values depending on the machine's TZ, and those timestamps drive snapshot ordering and previous-snapshot selection. Tests mask this by passing raw epoch integers.","sensor":"python -m unittest tests.sofa.test_quality -v, plus a test asserting scan_project(repo, now=datetime(2026,1,1)) raises QualityError and scan_project(repo, now=datetime(2026,1,1,tzinfo=timezone.utc)) records 2026-01-01T00:00:00Z."}
