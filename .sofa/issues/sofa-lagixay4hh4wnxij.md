---
schema: 1
id: sofa-lagixay4hh4wnxij
title: 'File separately: expose a single documented project accessor on Store (or…'
type: chore
created: '2026-12-13T10:08:50Z'
author: sofa
source: null
external_ref: sofa:review-finding:fc229a0a83c91e2fecb188683abb408ab994a53c195836a00bb259794dadb7ec
links:
- type: discovered-from
  target: sofa-816c15874475b100d1353aea97bbd6db
- type: duplicates
  target: sofa-uzrkkg2chqtxn7h4
attachments: []
---

Independently found by the review of sofa-816c15874475b100d1353aea97bbd6db (pull request #64) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py new inbox_all project-label resolution (getattr chain, additive insertion :103-228, approx :215-217)
scenario: A future Store refactor renames or removes the undocumented attribute the project label is read from; inbox_all then labels every entry with an empty string via the getattr fallback, with no error, and aggregated output loses project attribution.
expected: One documented Store accessor (or an explicit label parameter), so a rename fails loudly instead of degrading silently across the storage boundary.
observed: Still present in head: project = getattr(store, 'workspace', None) falling back to getattr(store, 'repo', ''). No implementer action this round — filed as its own work item last round; C6 remains green (entry project == str(path) asserted in test_inbox_all_aggregates_given_projects), executed 459/459.
evidence: Head diff read; C6 green in the executed run.
suggested fix: File separately: expose a single documented project accessor on Store (or accept explicit project labels in inbox_all's signature) and drop the two-name getattr fallback. Filed; must not hold this pull request.
