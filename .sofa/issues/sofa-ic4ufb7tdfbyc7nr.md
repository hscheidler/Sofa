---
schema: 1
id: sofa-ic4ufb7tdfbyc7nr
title: 'File as its own work item: extend the executed project checks…'
type: chore
created: '2026-12-13T22:11:12Z'
author: sofa
source: null
external_ref: sofa:review-finding:e572e7bd1239dde958900279587ea512b190e3b98dd05836297baf1a4dc02e99
links:
- type: discovered-from
  target: sofa-5122e89a1450baa2d35a16bd360da4a9
- type: blocks
  target: sofa-qp5c3zd7mil4bgs6
attachments: []
---

Independently found by the review of sofa-5122e89a1450baa2d35a16bd360da4a9 (pull request #110) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: config/process/process.sofa.yaml:322-325 (pinned check_commands; unit discovery pattern test_*.py) and tests/sofa/delivery_conformance.py:234-364 (ReviewResumeAfterKill, outside discovery)
scenario: The review kill-and-resume guarantee (relaunched Delivery.advance replays only unsettled perspectives, first perspective 0 transport calls, others 1, sum==len(perspectives)) is exercised end-to-end only by the new conformance sandbox case, which no automated check ever executes; the same gap already covered the pre-existing CompiledDelivery sandbox.
expected: Every important guarantee of the delivery resume behavior has at least one executed piece of evidence in the project checks, including the end-to-end fork/kill/relaunch scenario.
observed: The runner executed only the 643 discovered unit cases (pattern test_*.py); the implementer's verification states the sandbox is outside discovery and was not run end-to-end, and no executed or recorded run of ReviewResumeAfterKill exists; the only execution evidence for resume-partial is the unit-level guard.
evidence: Runner checks: unittest discover 643/643 (pattern test_*.py), lint/mypy exit 0; implementer handover 'sandbox outside test_*.py discovery (process.sofa.yaml extend_later), runner did not execute it end-to-end'; guard proofs cover only the unit-level reuse promise (SettledPerspectiveReuse, mutation pass); the sandbox additionally uses a forked child on the parent's SQLite-backed ledger, an interaction only real execution would validate; the guard docstring also claims publishing/done reuse while the fake pins only state 'done'.
suggested fix: File as its own work item: extend the executed project checks (process.sofa.yaml check_commands or an explicit conformance step) to run tests/sofa/delivery_conformance.py, record one green executed run of ReviewResumeAfterKill including the ledger-across-fork path, and while there pin or narrow the publishing-state claim in the SettledPerspectiveReuse docstring.
