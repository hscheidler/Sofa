---
schema: 1
id: sofa-dn3yub4frj4bex6m
title: 'File its own work item: refactor project() into stage helpers so the classify…'
type: chore
created: '2026-12-15T11:23:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:8f3a884e9660c3a3c4a9439e8077616edb2469f91428edcc19b849348e7f07e5
links:
- type: discovered-from
  target: sofa-f3a05307becace81fd7c8ed51bd02538
attachments: []
---

Independently found by the review of sofa-f3a05307becace81fd7c8ed51bd02538 (pull request #194) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/planning.py:658-811 (project(); lower bound from diff hunks @@ -656,7 and @@ -800,7 +799,11)
scenario: A maintainer modifying or reviewing the classify park-vs-gate branch must read project() from its definition near line 658 through the branch near 800, holding the restate check, research_carry clearing and gate dispatch in mind across at least 150 lines and four nesting levels, because the park/gate decision is only visible deep in one long body.
expected: The park-versus-gate decision reads as a bounded comprehension unit: project() split into stage helpers (restate check, evidence clearing, gate dispatch) so the branch and its explanatory comment sit in a unit that fits one screen.
observed: project() spans at least lines 658-811 per the diff hunk headers, with the gate dispatch nested four levels deep (`with writer(store):` plus three blocks; `if question:` at 12 spaces, call at 16). This diff did not add the depth: it only edits inside the branch, and its comments are accurate against the code.
evidence: Supplied diff hunk headers '@@ -656,7 ... def project(store, iid, run, actor, trace, pin, out):' and '@@ -800,7 +799,11 @@ def project' with their indentation; full file not supplied, so the end line is a lower bound.
suggested fix: File its own work item: refactor project() into stage helpers so the classify branch and the park/gate decision form one comprehension unit; must not hold this pull request.
