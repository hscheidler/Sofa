---
schema: 1
id: sofa-stgadygcjzuhi7gw
title: file a separate process item (not part of this pull request) amending…
type: chore
created: '2026-12-15T14:52:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:54c7157afe5aa1945badfd29ac7a55271bb97a9d504736f622a18db18547244a
links:
- type: discovered-from
  target: sofa-647d6d2ce1969749a38dec4924c8d832
- type: blocks
  target: sofa-ikvbpjhdf4foxty5
attachments: []
---

Independently found by the review of sofa-647d6d2ce1969749a38dec4924c8d832 (pull request #220) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: verification criterion c5-full-suite expected prose, task sofa-647d6d2ce1969749a38dec4924c8d832 (artifact ref config/process/process.sofa.yaml project_checks)
scenario: a verifier or reviewer executes the c5 done criterion (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') and compares the run output against the expected prose 'Ran 782 tests, OK'
expected: the expected prose should state the pass condition (exit 0, unfiltered suite, zero failures, no new diagnostic) without pinning an absolute suite count, so a passing run is recognizable without a baseline cross-check
observed: recorded executions at base d5609de and head 886ed5d both report 932/932 passed, exit 0, while the prose says 782; the mismatch predates this change (baseline already ran 932 pre-change) and the diff adds no tests
evidence: runner-recorded unit-tests check counts {passed:932,total:932} at head; verification record for c5-full-suite states baseline same 932/932 at d5609de; diff = 3 comment lines at config/process/process.sofa.yaml:343-345, no test added
suggested fix: file a separate process item (not part of this pull request) amending done-criterion authoring: drop hardcoded suite counts from expected prose, keep exit-0/unfiltered/zero-failure/no-new-diagnostic wording
