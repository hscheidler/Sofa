---
schema: 1
id: sofa-zzwrup3sazkfkpm3
title: 'File as its own work item: reword SEARCH to e.g. ''Search this dedupe pool''s…'
type: chore
created: '2026-12-14T04:26:58Z'
author: sofa
source: null
external_ref: sofa:review-finding:c35cb04cf34eaa108e6fd7298b6570d6a72d19609f932fceb4b5ea4e46f6a145
links:
- type: discovered-from
  target: sofa-590839329aba838d02504f2dbd4b497a
attachments: []
---

Independently found by the review of sofa-590839329aba838d02504f2dbd4b497a (pull request #121) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py:44-52 (SEARCH description; base wording 'the other open issues in this tracker' at src/sofa/research.py:43-49)
scenario: Dedupe model searches by path or labels; the pool intentionally includes issues closed inside the policy window (tests/sofa/test_planning_pool.py keeps recent-1), but matches carry only {id,title,description} with no status, and the tool description tells the model it is searching 'this tracker's open issues'.
expected: The description should state what the pool holds — open issues plus issues closed within window_seconds — so the model reads a returned closed original correctly.
observed: The head description (rewritten in this change) still says 'Search this tracker's open issues'; a recently closed issue can appear in matches. The mischaracterization predates the change and the change neither caused nor worsened it beyond carrying the phrase forward.
evidence: Base-versus-head wording in the supplied diff; pool inclusion of recent-closed rows pinned by test_planning_pool.py (recent-1 kept, stale-1 excluded) and by the base predicate; match key set {id,title,description} pinned by the Envelope guard (c6), so status cannot be added without breaking guards.
suggested fix: File as its own work item: reword SEARCH to e.g. 'Search this dedupe pool's issues (open, or closed within window_seconds)…'; do not add status to matches — the {id,title,description} shape is pinned by guards. Must not hold this pull request.
