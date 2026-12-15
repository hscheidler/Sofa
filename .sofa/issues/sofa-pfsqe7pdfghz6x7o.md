---
schema: 1
id: sofa-pfsqe7pdfghz6x7o
title: 'File its own work item (must not hold this PR): add a prove_guards case with
  a…'
type: chore
created: '2026-12-13T22:45:31Z'
author: sofa
source: null
external_ref: sofa:review-finding:16b7a8ff83d940303b717cdb0185c00afa541ce6525a26168865ba0ab1d70ff7
links:
- type: discovered-from
  target: sofa-b404d1d3989c8a5264e270e25a5b2112
- type: blocks
  target: sofa-f76lxjb4gjrbsgjz
attachments: []
---

Independently found by the review of sofa-b404d1d3989c8a5264e270e25a5b2112 (pull request #111) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/implement.py, Worker.prove_guards residual stale drop (implement.py:671-677 region, retained as unchanged context at head a20ad68a)
scenario: A pending guard's mutation preimage is present in the tree but the edit still fails to apply in the worktree (e.g. an ambiguous preimage), so prove_guard returns proof='fail' with a 'did not apply' detail and prove_guards silently drops the record with no rejected-list entry.
expected: The residual drop branch should either be pinned by a test that drives a pending 'fail'/'did not apply' proof through prove_guards, or be removed once the new mutation_occurs precheck is shown to intercept every non-apply cause.
observed: At head the branch survives, but the only test that exercised it (tests/sofa/test_implement.py:179-205) was rewritten per criterion C1 to return and assert proof='rejected'; both head ProveGuardsTests cases produce 'rejected' records, so no test at head reaches proof='fail' with 'did not apply' on a pending case — the branch is live only for ambiguous non-apply causes the precheck cannot see and is currently unpinned.
evidence: Diff hunk shows 'stale = ...' / 'if stale:' retained as unchanged context after the new rejected routing; head suite 646/646 and baseline 641/641 green, so nothing contradicts; derived by static reading of the supplied diff and tests, not executed.
suggested fix: File its own work item (must not hold this PR): add a prove_guards case with a fake prove_guard returning proof='fail' and detail 'the declared mutation did not apply' for a pending case, asserting the drop and the proofs exclusion; alternatively delete the residual branch once the precheck is shown to cover every non-apply cause.
