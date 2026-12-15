---
schema: 1
id: sofa-wvy2a2dztikesnva
title: 'File a separate wording work item: reword the SEARCH description to ''issues…'
type: chore
created: '2026-12-14T04:26:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:950dc269e9fc18477326d3a8eb0d2d92e82228cbc686bc1b13c34e84880c29a6
links:
- type: discovered-from
  target: sofa-590839329aba838d02504f2dbd4b497a
- type: duplicates
  target: sofa-zzwrup3sazkfkpm3
attachments: []
---

Independently found by the review of sofa-590839329aba838d02504f2dbd4b497a (pull request #121) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: src/sofa/research.py SEARCH tool description (rewritten by this change) vs src/sofa/planning.py dedupe pool predicate
scenario: A model in a dedupe step calls search_issues; the backing pool keeps issues closed within the policy window (status=='closed' with closed_at >= since) and the returned matches carry no status field, so the model cannot tell open from recently closed.
expected: The tool description should state what the search actually covers: issues on the tracker from the recent policy window, open or recently closed.
observed: The rewritten description still says 'Search this tracker's open issues and return {matches, total, truncated, window_seconds}' although the pool it searches includes recently closed issues; matches are {id,title,description} only. The base revision carried the same wrong claim ('the other open issues in this tracker') over the same pool, so the mismatch predates this change; the rewrite removed 'other' but kept the inaccurate 'open'.
evidence: Head diff: planning.py dedupe branch keeps closed rows with closed_at >= since; runner.py both branches project {id,title,description}; research.py SEARCH text at head. Guard c8 (tests/sofa/test_planning_pool.py) pins the pool semantics including 'recent-1' closed row inclusion. Base text visible in the diff hunk.
suggested fix: File a separate wording work item: reword the SEARCH description to 'issues from the recent window (open or recently closed)' or similar, or project status into matches; not required for this pull request.
