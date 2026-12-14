---
schema: 1
id: sofa-qyqxfkoa6gck73b3
title: 'File as its own work item (runner tooling, not this pull request): run…'
type: chore
created: '2026-12-13T21:44:37Z'
author: sofa
source: null
external_ref: sofa:review-finding:a7825f2dc691ba39195ed0c6e07871aa2495a8570d28b1ded216e8472ad372c8
links:
- type: discovered-from
  target: sofa-77f212936f920b73f8e062788ea0dbdd
- type: blocks
  target: sofa-tbdrjecgtmatthat
- type: duplicates
  target: sofa-cuam2cb7r2zmde42
attachments: []
---

Independently found by the review of sofa-77f212936f920b73f8e062788ea0dbdd (pull request #109) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: runner test inventory (collection artifact), not this diff: unittest.loader._FailedTest entries for tests.sofa.test_report, tests.sofa.test_dashboard, tests.sofa.test_report_corrupt_ledger and ~37 other green sofa modules
scenario: An operator or later agent reads the runner test inventory to judge which modules import. Dozens of modules that pass in the executed suite appear as unittest.loader._FailedTest.
expected: The inventory reflects each module's true collect status, or records beside it why collection ran without src on the import path.
observed: Inventory lists green, importable modules as loader failures because the collector ran without PYTHONPATH=src, while the pinned suite command (PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py') passes 645/645 on head a7f24650. The artifact predates this change: it covers tests/sofa/test_report.py and tests/sofa/test_dashboard.py, which this diff does not touch, and the diff edits no collector or configuration.
evidence: Executed checks on head: unit-tests 645/645 exit 0 with PYTHONPATH=src; lint and mypy exit 0 with zero diagnostics; diff shows one added test file and zero src paths; same _FailedTest shape on pre-existing modules absent from the diff.
suggested fix: File as its own work item (runner tooling, not this pull request): run inventory collection with PYTHONPATH=src to match the pinned commands in config/process/process.sofa.yaml:320-324, or record the collector's import mechanism next to the inventory, so green modules stop being listed as unittest.loader._FailedTest.
