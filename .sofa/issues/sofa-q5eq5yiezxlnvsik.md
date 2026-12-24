---
schema: 1
id: sofa-q5eq5yiezxlnvsik
title: Rewrite criterion C2's check to the executable case, e.g. PYTHONPATH=src python…
type: chore
created: '2026-12-20T00:04:09Z'
author: sofa
source: null
external_ref: sofa:review-finding:c2-criterion-declares-an-unexecutable-prose-check
links:
- type: discovered-from
  target: sofa-55680c43020c501544c7089178260c5f
attachments: []
---

Independently found by the review of sofa-55680c43020c501544c7089178260c5f (pull request #393) and filed rather than fixed there.

severity: trivial
attribution: pre-existing-unrelated
location: task sofa-55680c43020c501544c7089178260c5f criterion C2 check string (artifact README.md:1-302); executable bound case tests.sofa.test_readme_visitor_guards.ReadmeVisitorGuards.test_c2_five_visitor_headings_lead_the_readme
scenario: A later verify or review pass resolves criterion C2 from its declared check string 'rg -n ... README.md and assert ordering visitor topics first' instead of the bound executable case.
expected: Every executable criterion names a command the runner can run, record and prove.
observed: C2's declared string is prose with an embedded command; the runner records it not-run ('no shell command to run') and the pass rests on the sibling case's green suite run plus its mutation proof at head 61c9c58f.
evidence: Criterion C2 check string and the runner not-run record in this packet; guard proof pass for test_c2_five_visitor_headings_lead_the_readme at head 61c9c58f; the upstream verify handover already recorded the same residual.
suggested fix: Rewrite criterion C2's check to the executable case, e.g. PYTHONPATH=src python -m unittest tests.sofa.test_readme_visitor_guards.ReadmeVisitorGuards.test_c2_five_visitor_headings_lead_the_readme -v, and state the ordering claim as that case's assertion.
base revision: 25f26daef81af82c30c8fe9705c319c52ab5d272
base probe: unprobed
