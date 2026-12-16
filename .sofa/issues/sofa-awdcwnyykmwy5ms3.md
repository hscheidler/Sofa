---
schema: 1
id: sofa-awdcwnyykmwy5ms3
title: 'File a small hygiene work item: strip absolute suite counts from done-criterion…'
type: chore
created: '2026-12-15T14:53:09Z'
author: sofa
source: null
external_ref: sofa:review-finding:ba66b13cd32041509538c843c8aa78cc7126ba776e959048b38dd4a4ddc0beca
links:
- type: discovered-from
  target: sofa-647d6d2ce1969749a38dec4924c8d832
- type: duplicates
  target: sofa-stgadygcjzuhi7gw
attachments: []
---

Independently found by the review of sofa-647d6d2ce1969749a38dec4924c8d832 (pull request #220) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: task sofa-647d6d2ce1969749a38dec4924c8d832 done-criterion c5-full-suite expected prose ('Ran 782 tests'); no repository artifact carries the number - the underlying check command is config/process/process.sofa.yaml project_checks.sofa
scenario: A reader or future verifier compares any recorded full-suite run against the c5 expected prose: the prose says 'Ran 782 tests' while both the base run at d5609de and the head run at 886ed5d record 932/932 passed.
expected: Done-criterion prose should state conditions that hold at any revision - exit 0, full unfiltered unittest discovery, zero failures, no new diagnostic line - never an absolute suite count, which drifts every time tests are added.
observed: The criterion hardcodes 'Ran 782 tests'. The count was already 932 before this change, so the mismatch predates and is independent of this comment-only diff; the verify step adjudicated it by cross-checking the baseline and kept the substantive requirements satisfied.
evidence: Recorded checks at head: counts 932 passed / 932 total, exit 0, diagnostics []; verification evidence records the identical 932/932 at base d5609de. The diff adds only comment lines and no tests, so it cannot move the count.
suggested fix: File a small hygiene work item: strip absolute suite counts from done-criterion prose (keep the exit-0 / full-unfiltered-suite-passed / zero-failures / no-new-diagnostics wording) so criteria cannot drift as tests are added. Nothing to change in this pull request; this must not hold the merge.
