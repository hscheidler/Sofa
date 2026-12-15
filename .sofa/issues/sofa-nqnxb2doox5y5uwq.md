---
schema: 1
id: sofa-nqnxb2doox5y5uwq
title: 'File a separate work item: at head run `PYTHONPATH=src python -m unittest…'
type: chore
created: '2026-12-15T08:05:51Z'
author: sofa
source: null
external_ref: sofa:review-finding:5f6f8a0137b799d112fc15bf331fdfc1b9b879e03ce9301ea0acdd5152c198a8
links:
- type: discovered-from
  target: sofa-d939d08d88bf5e2fb4ea92b6e54f71ed
attachments: []
---

Independently found by the review of sofa-d939d08d88bf5e2fb4ea92b6e54f71ed (pull request #172) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/test_worker_git_no_args.py (protected sensor); suite accounting at head 6bff4a1
scenario: The standard unfiltered suite run is relied on to execute the protected reproduction sensor pinned by criterion C1
expected: tests.sofa.test_worker_git_no_args.WorkerGitNoArgsTest.test_zero_arg_git_raises_refused is collected and executes in every unfiltered suite run on the branch
observed: Not confirmed at head: the named single-case result is not recorded in the inputs, and the case-count arithmetic is ambiguous (base recorded 790 passed / 1 error, head recorded 792/792 with delta +2 new guard cases, leaving one case unaccounted if the repro module were collected); the verify step records the same gap as an assumption. The C1 promise itself is unaffected — the guard case executes it at head with a strictly stronger no-spawn assertion and a passing mutation proof
evidence: Count fields in the runner check records; verify handover 'reproduction module not collected in this lineage'; guard case tests/sofa/test_worker_git_guard.py:24-30 green with mutation proof pass
suggested fix: File a separate work item: at head run `PYTHONPATH=src python -m unittest tests.sofa.test_worker_git_no_args.WorkerGitNoArgsTest.test_zero_arg_git_raises_refused` and inspect discovery collection for tests/sofa/test_worker_git_no_args.py; if it is uncollected, repair collection or record the exclusion so the protected sensor executes in the standard suite
