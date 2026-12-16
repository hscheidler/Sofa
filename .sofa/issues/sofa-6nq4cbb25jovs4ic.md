---
schema: 1
id: sofa-6nq4cbb25jovs4ic
title: Confirm the DELIVERY_CONTRACTS['protect-tests'] permitted-set sentence is…
type: chore
created: '2026-12-16T05:26:30Z'
author: sofa
source: null
external_ref: sofa:review-finding:d5343efc691387f07a3d81a867ea923875114061cc6700655c6c4abbb041d39c
links:
- type: discovered-from
  target: sofa-47f35aeb199151639752103425f57bb8
attachments: []
---

Independently found by the review of sofa-47f35aeb199151639752103425f57bb8 (pull request #179) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/delivery.py DELIVERY_CONTRACTS['protect-tests'] (diff hunk @@ -32,7 +32,7 @@, head db4dcdac); pin test tests/sofa/test_implement.py ProtectContractTests (D1 label)
scenario: A reader of sofa-47f35aeb's record reconciles the task text ('do not modify delivery.py') against the branch head and finds a delivery.py modification with no owning criterion in this task's record; without an owning item, a later contract cleanup or revert of 'unauthorized' delivery.py changes would delete a sentence whose pin (ProtectContractTests) then fails the suite.
expected: The protect-tests contract sentence addition should be owned and recorded by the task whose criterion demands it (the D1-labelled pin), so the task text forbidding delivery.py edits in sofa-47f35aeb and the shipped head are reconciled without either task's sensor breaking.
observed: The head modifies the protect-tests contract sentence while this task's description says do not modify delivery.py; the edit is executed and pinned but its provenance points to sibling work on the shared branch, not to this task's implementer, whose demanded surface (guard_gaps, the check-build branch and the two named cases) honors the constraint.
evidence: Base..head diff hunk on src/sofa/delivery.py DELIVERY_CONTRACTS['protect-tests'] adding '; the declared touchpoints and the new-test allowance bound every guard edit.'; task text for sofa-47f35aeb says 'do not modify delivery.py'; verification handover states the base..head diff carries sibling-task commits and flags the edit for review scope ruling; the pin test carries a D1 label while this task's criteria are C2/C4; the executing case tests.sofa.test_implement.ProtectContractTests.test_the_protect_tests_contract_states_the_permitted_set is in the collected inventory at head db4dcdac and the suite passed 874/874.
suggested fix: Confirm the DELIVERY_CONTRACTS['protect-tests'] permitted-set sentence is recorded under its owning task's criterion (the D1-labelled ProtectContractTests pin); if no item owns it, file one that records the sentence and its executing pin. Do not revert the sentence inside sofa-47f35aeb: removing it would fail test_the_protect_tests_contract_states_the_permitted_set and break the suite.
