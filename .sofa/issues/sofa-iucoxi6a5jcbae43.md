---
schema: 1
id: sofa-iucoxi6a5jcbae43
title: File a follow-up work item to locate the production checked_output call site…
type: chore
created: '2026-12-15T16:30:46Z'
author: sofa
source: null
external_ref: sofa:review-finding:46f154d21b7eeb64c1f88a5a13052b468bfb439726e827c67ee0e8a0cd458be0
links:
- type: discovered-from
  target: sofa-080bdb8f3acc5f27bb0358222127a472
- type: duplicates
  target: sofa-mmei4pwrxkir22ea
attachments: []
---

Independently found by the review of sofa-080bdb8f3acc5f27bb0358222127a472 (pull request #238) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: production caller of src/sofa/planning.py checked_output (call site not in supplied sources; gate armed at src/sofa/planning.py:530-533 and :545-549)
scenario: An implement step produces a design or a plan whose task touchpoints cite a file, symbol or test case absent at the base revision, and the pipeline stores it because no production caller passes the base-revision snapshot into checked_output, leaving tree=None on the real path.
expected: The described end-to-end protection: a design or plan naming something absent at base is refused with the resolve message before the define-done or plan store in the production flow.
observed: The gate contract is fully delivered and guard-proven at the checked_output level (C5, C6 pass with executed mutation proofs), but with tree defaulting to None the citation gate arms only when a caller binds the snapshot; no supplied source shows a production caller doing so, and the implementer's own handover records the same open observation with a proposed follow-up.
evidence: Diff hunks touch only the checked_output signature, refuse_unresolved, and the two step branches; no caller change is present. Suite 1090/1090 green including both new guard cases running the tree-bound path with the real resolver against a real fixture tree. Implementer handover: 'no supplied caller binds tree at the production checked_output call site'.
suggested fix: File a follow-up work item to locate the production checked_output call site and pass the base-revision snapshot as tree, with a guard that the production path raises Refused for a citation absent at base; do not hold this pull request, whose declared criteria (C5, C6) are met.
