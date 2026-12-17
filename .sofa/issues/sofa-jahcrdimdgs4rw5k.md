---
schema: 1
id: sofa-jahcrdimdgs4rw5k
title: File a work item to extend tests/sofa/test_research_refusal.py with…
type: chore
created: '2026-12-15T10:14:01Z'
author: sofa
source: null
external_ref: sofa:review-finding:57e77c536ecd0534233aec3ddaee7b6142ccff6449c7101a79bc5be953dcbb38
links:
- type: discovered-from
  target: sofa-112901b66562da0b462d090b35ede898
- type: blocks
  target: sofa-aytqpqznbvmgknms
attachments: []
---

Independently found by the review of sofa-112901b66562da0b462d090b35ede898 (pull request #177) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py search() refusal clauses at head ~:79 (query), ~:92 (closed), ~:96 (closed_within_seconds), ~:100 (empty-filter); exact-message pins live only in tests/sofa/test_research_refusal.py for the then_answer, path and labels clauses
scenario: A future edit re-introduces a divergent literal message at one of the four refusal clauses that carry no committed pin — the exact typo class this extraction exists to prevent — and the suite stays green.
expected: Every search_issues refusal clause is pinned by a committed guard asserting the exact shared message, so any clause drifting off _SEARCH_ARGS fails the suite.
observed: tests/sofa/test_research_refusal.py pins exactly three refusal cases (non-bool then_answer, blank path, blank label) plus the valid envelope case; the query, closed, closed_within_seconds and empty-filter raises have no exact-message guard, and C4's all-sites check is a runner checklist rather than a committed test. The in-code comment's claim that editing one clause's message alone is caught holds only for the three pinned clauses.
evidence: Head diff and source: 7 raise sites (~:76,:79,:83,:88,:92,:96,:100) all use _SEARCH_ARGS; the new test file holds exactly 3 refusal cases + 1 envelope case; the guard entries' own mutations model per-clause message drift, confirming clause-level drift is the threat, and only 3 of 7 clauses have a case.
suggested fix: File a work item to extend tests/sofa/test_research_refusal.py with exact-message guard cases for the query, closed, closed_within_seconds and empty-filter refusal clauses, each case passing on base and head.
