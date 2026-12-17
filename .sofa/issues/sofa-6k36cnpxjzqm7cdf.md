---
schema: 1
id: sofa-6k36cnpxjzqm7cdf
title: Correct the C6 criterion text's fourth tool name from read_issue to…
type: chore
created: '2026-12-16T18:16:06Z'
author: sofa
source: null
external_ref: sofa:review-finding:830443b7a721513a7107ced51da533baf3a66c33fa24fb0bb40657e73ca052b9
links:
- type: discovered-from
  target: sofa-40c15ac0ba81f1df81cb65dcd3c60bf6
- type: duplicates
  target: sofa-hvzum2sucbeuitfe
attachments: []
---

Independently found by the review of sofa-40c15ac0ba81f1df81cb65dcd3c60bf6 (pull request #216) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: Task criterion C6 tool-list element (supplied criteria text) vs src/sofa/research.py INSPECT/SEARCH/MEMORY tool tables
scenario: A reviewer reconciles the done criterion 'tool list = [inspect_source, search_issues, read_issue]' against the head guard's pinned [inspect_source, search_issues, read_memory] and must re-derive each round whether a read_issue tool was intended and dropped.
expected: The criterion's tool-list element names the tools the code base ships and every research step offers.
observed: The code base declares exactly three research tool shapes - inspect_source, search_issues, read_memory - unchanged at base and head; no read_issue tool exists in the supplied evidence; the change's guard asserts the shipped list and documents the mismatch as a deciding question for the design step. Decided here: read_memory is the correct surface; the criterion's fourth element is a naming slip for the memory reader.
evidence: Guard assertion and comment in tests/sofa/test_research_search_filters.py EveryResearchStepGetsThePool; tests.sofa.test_runner.ReadMemoryTests.test_memory_call_reads_a_key_or_links; test_separate_defects_keeps_its_research_tools; verification record read research.py tool tables.
suggested fix: Correct the C6 criterion text's fourth tool name from read_issue to read_memory; if a read_issue surface was genuinely intended, file it as its own enhancement item - no consumer or implementation evidence exists, so text correction is the action. Filed separately; must not hold this PR.
