---
schema: 1
id: sofa-u6h34icpvbtxwxpx
title: 'File as its own work item: when a task''s branch integrates upstream changes…'
type: chore
created: '2026-12-15T09:31:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:b29c134bf378fbd562b81bd1c4fad6ac5b1e72d324a25f0eb32c81be26876165
links:
- type: discovered-from
  target: sofa-ca2aaa141a7b577934abeea61104f32b
attachments: []
---

Independently found by the review of sofa-ca2aaa141a7b577934abeea61104f32b (pull request #155) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: criteria C8-delete-not-applicable, C9-no-rejected-channel, C10-reproduction-sensor (revision aecacf4 premises)
scenario: A later task re-runs verification or review on this or a descendant branch with the criteria text as supplied: the aecacf4-pinned grep expectations cannot be reproduced, so the verifier must re-adjudicate intent each time.
expected: Criteria executable against the comparison boundary (base..head) should have expectations pinned to revisions the runner actually holds, or state their operative decision independently of a revision-specific grep.
observed: At the candidate tree the pinned grep expectations are false (mutation_occurs defined in src/sofa/implement.py and tested in tests/sofa/test_implement.py; 'rejected' appears throughout the prove_guards region), yet the criteria's operative decisions (no branch removal, no rejected channel introduced by this task, stray test absent and never edited to pass) are all true and were scored pass on that basis.
evidence: C8 pins `grep -rn mutation_occurs src tests` to empty at aecacf4 and C9 pins 'rejected' hits to only :532,:545 at aecacf4, while head afc05ab provably contains both (MutationOccursTests in the inventory; rejected=None parameter and proof='rejected'/'stale-old'/'did-not-apply' records in the head sources). The adjudication of these criteria is already recorded in the verification record for this task, so nothing in this change is blocked; what remains is housekeeping: criteria authored against aecacf4 should be re-derived against the merge base after an upstream merge so their grep premises do not go stale.
suggested fix: File as its own work item: when a task's branch integrates upstream changes after criteria were authored, re-derive revision-pinned criteria expectations (or restate them as operative decisions) so verify steps need not choose intent over letter. No change to this pull request.
