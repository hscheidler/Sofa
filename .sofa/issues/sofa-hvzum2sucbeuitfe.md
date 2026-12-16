---
schema: 1
id: sofa-hvzum2sucbeuitfe
title: Decide whether the research toolset owes a read_issue tool or the C6 tool-list…
type: chore
created: '2026-12-16T18:16:28Z'
author: sofa
source: null
external_ref: sofa:review-finding:a087889cba5910cbc72d348bd2fb9399245632b1fa13496ca4ebe5797ee67c73
links:
- type: discovered-from
  target: sofa-40c15ac0ba81f1df81cb65dcd3c60bf6
- type: blocks
  target: sofa-vq2jph7g4kkidvp3
attachments: []
---

Independently found by the review of sofa-40c15ac0ba81f1df81cb65dcd3c60bf6 (pull request #216) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/research.py tool tables (INSPECT/SEARCH/MEMORY) versus the C6-every-step-gets-tracker tool-list clause
scenario: A maintainer mapping C6's literal expectation 'tool list = [inspect_source, search_issues, read_memory, read_issue]' against the shipped research toolset finds three tools and no read_issue surface, so either the criterion over-specifies the contract or a fourth tool is owed to research steps.
expected: The process criterion's tool-list clause matches the offered research toolset, or the owed tool is designed.
observed: Head offers exactly [inspect_source, search_issues, read_memory]; the C6 guard asserts the three-name list and records read_issue as a deciding question for the design step because research.py declares exactly three tool shapes and research.py is outside this diff's declared touchpoints; verify passed C6 on that basis. Not caused by this change - the tool table predates it and the diff does not touch it.
evidence: Criterion C6 expected text; the guard's offered-tools assertion and its deciding-question comment in tests/sofa/test_research_search_filters.py EveryResearchStepGetsThePool; verify C6 pass evidence at head b65d177.
suggested fix: Decide whether the research toolset owes a read_issue tool or the C6 tool-list clause is corrected to the three shipped tools; record the decision against the criterion.
