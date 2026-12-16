---
schema: 1
id: sofa-lj6xsxc7pn5qosbz
title: 'File its own work item: add acceptance-path cases (valid query with…'
type: chore
created: '2026-12-15T14:42:56Z'
author: sofa
source: null
external_ref: sofa:review-finding:25840fd9f2d424bd73387c5f3ec0dd891bbf168b7436b0b634ebc9c7593baf87
links:
- type: discovered-from
  target: sofa-7457b0c2782e218f4c3d6011ea5ca483
attachments: []
---

Independently found by the review of sofa-7457b0c2782e218f4c3d6011ea5ca483 (pull request #217) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_research_refusal.py (all four cases assert Refused); acceptance paths of src/sofa/research.py search()
scenario: A caller passes a valid argument set - a within-limits query with closed='only' or 'exclude', or a 2000-character query at the boundary, or closed_within_seconds=0 - and expects the search to proceed to the tracker.
expected: Valid-input acceptance behavior of search_issues is pinned by tests, so a regression that wrongly refuses valid arguments or drops the tracker call fails a test.
observed: The new file pins only the refusal clauses (query :76, closed :89, closed_within_seconds, empty filter); no case in it drives a valid argument set through to the tracker, and project-wide acceptance coverage could not be confirmed from the supplied evidence.
evidence: Diff at head shows all four cases end in assertRaises(Refused) plus tracker.calls == []; no acceptance case exists in the file. The supplied inventory shows tests.sofa.test_research_search_filters as a unittest.loader._FailedTest while the same-head runner check ran the full suite green with zero errors, so that module's coverage status is unresolved from supplied evidence alone.
suggested fix: File its own work item: add acceptance-path cases (valid query with closed='only' and closed='exclude' asserting the tracker receives the stripped query and filters; a 2000-character boundary query accepted; closed_within_seconds=0 accepted) or confirm existing coverage in tests.sofa.test_research_search_filters and close the item.
