---
schema: 1
id: sofa-vqm2v3ranldffc37
title: 'Original: a future change renames or drops a key of the dedupe-pool row…'
type: chore
created: '2026-12-15T19:02:52Z'
author: sofa
source: null
external_ref: sofa:review-finding:9d89426a06b14476b915be8aa13512e8bc63b328a8d39b516c0ee86304b18045
links:
- type: discovered-from
  target: sofa-68bf105819d15cac8864f472861acca4
attachments: []
---

Independently found by the review of sofa-68bf105819d15cac8864f472861acca4 (pull request #242) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: none
scenario: Original: a future change renames or drops a key of the dedupe-pool row projection (for example title or closed_at), or pool_row drifts from the tracker-search projection it is meant to keep in step with, and the maintainer consulting the code expects the failure at tests/sofa/test_pool_row.py — a file that did not exist.
expected: none
observed: none
evidence: none
suggested fix: none
