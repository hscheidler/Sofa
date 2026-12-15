---
schema: 1
id: sofa-jcxd3ot5fl25cbxe
title: 'File a wording item: reword the SEARCH description to say the search covers…'
type: chore
created: '2026-12-14T04:26:45Z'
author: sofa
source: null
external_ref: sofa:review-finding:efa30a0cddaa234078c977a4817216f8edcc4e58f20c4d1d39c5d3d73c687db4
links:
- type: discovered-from
  target: sofa-590839329aba838d02504f2dbd4b497a
- type: duplicates
  target: sofa-zzwrup3sazkfkpm3
attachments: []
---

Independently found by the review of sofa-590839329aba838d02504f2dbd4b497a (pull request #121) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py SEARCH description ('Search this tracker's open issues') vs src/sofa/planning.py dedupe pool exclusion (closed rows kept when closed_at >= since)
scenario: The model reads the search_issues description, calls a filtered search, and receives matches from the dedupe pool that include issues closed within the policy window (tests/sofa/test_planning_pool.py row 'recent-1'); matches carry only {id,title,description}, so the model cannot tell a match is closed.
expected: The tool description should match the searchable population: open issues plus issues closed within window_seconds.
observed: The description says 'open issues' although the pool provably includes recently closed rows; the base description made the same claim over the same pool, so the mismatch already exists on main and is not caused by this change.
evidence: Base SEARCH text 'Search the other open issues in this tracker'; new text keeps the 'open issues' claim; planning.py keeps closed rows with closed_at >= since; test_planning_pool.py expects 'recent-1' (status closed, closed 2099) inside _pool and asserts _shown includes it.
suggested fix: File a wording item: reword the SEARCH description to say the search covers open issues and issues closed within the last window_seconds (e.g. 'open issues and those closed within window_seconds'); do not change the match shape.
