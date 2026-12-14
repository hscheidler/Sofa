---
schema: 1
id: sofa-uzrkkg2chqtxn7h4
title: 'Filed separately: expose a single documented project accessor on Store (or…'
type: chore
created: '2026-12-13T10:08:54Z'
author: sofa
source: null
external_ref: sofa:review-finding:3f535c94db5a3c94c69f6c0eeb53b9e9cb0478550352995a9cde5a3598a2ef2f
links:
- type: discovered-from
  target: sofa-816c15874475b100d1353aea97bbd6db
- type: blocks
  target: sofa-7jvbz56s3mg6zwzx
attachments: []
---

Independently found by the review of sofa-816c15874475b100d1353aea97bbd6db (pull request #64) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py new inbox_all project-label resolution (getattr chain, additive insertion :103-228, approx :215-217)
scenario: A future Store refactor renames or removes the undocumented attribute the project label is read from; inbox_all then labels every entry with an empty string via the getattr fallback, with no error, and aggregated inbox output loses project attribution.
expected: The project label comes from one documented Store accessor (or an explicit label parameter), so a rename fails loudly (AttributeError or mypy) instead of degrading silently across the storage boundary.
observed: Unchanged in head: inbox_all still resolves the label via getattr(store, 'workspace', None) falling back to getattr(store, 'repo', '') with no declaration, type or pin of which attribute is the contract. Remains filed as its own work item; not part of this pull request.
evidence: Head diff read: the two-name getattr fallback is present as previously recorded; no accessor was introduced this round.
suggested fix: Filed separately: expose a single documented project accessor on Store (or accept explicit project labels in inbox_all's signature) and drop the two-name getattr fallback so a rename cannot silently empty the labels.
