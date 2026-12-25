---
schema: 1
id: sofa-fzdmhdxk374vjhmz
title: Teach the criterion-check classifier to recognize -c-style executable commands…
type: chore
created: '2026-12-20T04:41:26Z'
author: sofa
source: null
external_ref: sofa:review-finding:criterion-check-classifier-misreads-python-c-as-prose
links:
- type: discovered-from
  target: sofa-cb8742d58500b7f5513ce03de8d01dd2
attachments: []
---

Independently found by the review of sofa-cb8742d58500b7f5513ce03de8d01dd2 (pull request #417) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: verify criterion-check execution classifier in the sofa runner (behavior pinned by tests.sofa.test_criterion_checks.ExecutionTests.test_prose_or_empty_check_is_not_run_with_reason and tests.sofa.test_criterion_checks_guard.ProseShapeTests; observed on task sofa-cb8742d58500b7f5513ce03de8d01dd2 criterion c2-skill-caveat)
scenario: A verify step receives an executable criterion check of the shape PYTHONPATH=src python -c '...assert token presence...' (here c2-skill-caveat, which collapses the SKILL.md text and asserts 'revision' and 'candidate tree' or 'not yet executed').
expected: The classifier recognizes the python -c command as executable and records an executed record with the real in-tree result.
observed: The criterion record is status not-run with reason 'no shell command to run: check is empty or prose', so an executable check is recorded as not run with a wrong reason.
evidence: Criterion record in the verify result: status not-run, reason 'no shell command to run: check is empty or prose', while the check field is a manifest python -c shell command; its assertions are subsumed by the two green guard cases, so no wrong verdict resulted on this task.
suggested fix: Teach the criterion-check classifier to recognize -c-style executable commands (python -c '...'), execute them in tree, and record the real exit/result instead of the prose not-run reason. Machine-checkable acceptance: a criterion check shaped 'PYTHONPATH=src python -c ...assert...' records an executed record, and the existing prose tests still refuse prose/empty checks.
base revision: 47b7be85febfd833987d08b8c78b624a884f093e
base probe: unprobed
