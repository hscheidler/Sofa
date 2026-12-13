---
schema: 1
id: sofa-hkp4yauoi47ychla
title: File a work item to execute the conformance module in the standard suite -
  e.g.…
type: chore
created: '2026-12-13T00:03:11Z'
author: sofa
source: null
external_ref: sofa:review-finding:2faca45fe8f88a8d2f35834eb7a368665fbd0cb298cbc84eefefcd81ae9ec272
links:
- type: discovered-from
  target: sofa-769a527f874aa17ed6ead0131357b120
- type: blocks
  target: sofa-ko6rs7jaa66mvets
- type: blocks
  target: sofa-uhe63ghooqdtbxf4
attachments: []
---

Independently found by the review of sofa-769a527f874aa17ed6ead0131357b120 (pull request #71) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: tests/sofa/project_planner_conformance.py (module naming already present at base 1793db9) versus config/process/process.sofa.yaml:324 pattern 'test_*.py'
scenario: A future regression in the chufu init flow (timeout validation, pool funding, operator limits) after this round: the full unit suite never imports the conformance module, so the breakage passes 476/476 green and only manual execution would surface it.
expected: Init-flow conformance, including its failure path ('less than the step timeout', no project.json on failure), executes as part of the standard suite or an equivalently pinned check.
observed: The exclusion predates this change (same module name at base); this change adds in-module assertions plus two static text guards, which pin substrings but do not execute the flow, so the suite cannot catch init-flow regressions today or after this change.
evidence: process.sofa.yaml:319-325 defines exactly lint/types/unit-tests with pattern 'test_*.py' (pinned verbatim by tests/sofa/test_process_check_commands_guard.py); test_inventory shows no conformance cases; the base diff context shows the module already named project_planner_conformance.py at 1793db9.
suggested fix: File a work item to execute the conformance module in the standard suite - e.g. a project_checks entry 'PYTHONPATH=src python -m unittest tests.sofa.project_planner_conformance' with expect exit-zero, or renaming/wrapping the module into the 'test_*.py' discovery pattern - without weakening the full-unfiltered-suite guarantee pinned at process.sofa.yaml:319-325.
