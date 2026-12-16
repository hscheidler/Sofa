---
schema: 1
id: sofa-jtkwv4ss5fmo6x62
title: 'File its own work item, never part of this PR: add a dispatch-level sensor…'
type: chore
created: '2026-12-14T23:28:48Z'
author: sofa
source: null
external_ref: sofa:review-finding:05e5ec36a6e9c4c181354d2012910f7b2afe3e27e8244a188e82487c7cae999d
links:
- type: discovered-from
  target: sofa-d43bcd064cec07d8de2ebf13ca81ee5a
- type: duplicates
  target: sofa-poiefmsadjqbecbf
attachments: []
---

Independently found by the review of sofa-d43bcd064cec07d8de2ebf13ca81ee5a (pull request #157) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/runner.py dispatch ref-construction call site (the referenced_branch_text call, near :636); guards list contains no mutation at this call site
scenario: A future edit to dispatch's ref construction — reverting to title+description only, or passing a field other than the item metadata — silently stops carrying metadata.impl.branch into the searched text.
expected: A sensor fails on such a wiring regression: reconciliation items carrying impl.branch keep their branch in the fetched ref set, and a call-site mutation that drops it turns a case red.
observed: No sensor covers the call site. The c2/c3 guard mutations target the referenced_branch_text body; the origin-filter mutation targets research.py; the existing prose-carry case pins the title+description path, not dispatch's metadata path. A wiring regression would leave all 787 cases green while reconciliation snapshots silently lose the carried branch.
evidence: Supplied guards list: six mutations, none at the dispatch call site (helper body ×2, research.py rev-parse prefix, unused import, return annotation, research tmp bind). Task criteria c2/c3 define the sensors at the helper level by design; the diff adds only helper-level cases; main's runner.py:563 built the ref text inline with no direct sensor either.
suggested fix: File its own work item, never part of this PR: add a dispatch-level sensor (extend SnapshotBranchTests or the route/call-site guard) that pins dispatch passing the item's metadata.impl.branch into referenced_branches, plus a call-site mutation guard (revert the wiring → case fails). The change itself is correct and must not hold this pull request.
