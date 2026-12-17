---
schema: 1
id: sofa-rbtx5dz4ab3yedxh
title: rewrite criterion C6 to name the file's actual pre-existing cases…
type: chore
created: '2026-12-15T15:05:30Z'
author: sofa
source: null
external_ref: sofa:review-finding:6bb497af0bf1c06016fe9b4341089604dcb52401e031128fc16dc199e2308a96
links:
- type: discovered-from
  target: sofa-6cfe27d6d19c5207f7d3ecdb1d19ba92
- type: blocks
  target: sofa-4jewklkgwizxtzig
attachments: []
---

Independently found by the review of sofa-6cfe27d6d19c5207f7d3ecdb1d19ba92 (pull request #223) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: task sofa-6cfe27d6d19c5207f7d3ecdb1d19ba92 done criterion C6-existing-pins-intact (references tests/sofa/test_research_refusal.py case names that exist at neither ef0796b nor 7e78eb3)
scenario: a later reader or auditor re-checks this task's done criteria literally and looks for the three refusal cases named '(then_answer, path, labels)' plus a 'valid envelope case' in tests/sofa/test_research_refusal.py
expected: criterion C6 names cases that exist in the file it points at, so the check is runnable as written
observed: C6 names cases absent at base and head (head class holds exactly six cases per the runner inventory: query, closed, closed_within_seconds, empty-filter refusals plus the two added here); the substance C6 protects - pre-existing pins green and unedited - does hold and was verified
evidence: runner test inventory at head lists no case named for then_answer, path or labels in this file; the diff between ef0796b and 7e78eb3 adds only the class-comment edit and two methods, so no such case existed at base either; suite delta 1052->1054 equals the two added methods
suggested fix: rewrite criterion C6 to name the file's actual pre-existing cases (test_query_refusals_carry_the_exact_search_issues_message, test_closed_refusal_keeps_the_exact_message, test_closed_within_seconds_refusals_keep_the_exact_message, test_empty_filter_refusal_keeps_the_exact_message) and drop the nonexistent valid-envelope reference; do not touch the change under review
