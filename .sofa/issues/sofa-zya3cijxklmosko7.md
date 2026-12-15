---
schema: 1
id: sofa-zya3cijxklmosko7
title: 'File as its own work item, outside this pull request: make the dedup probe
  fail…'
type: chore
created: '2026-12-14T02:43:17Z'
author: sofa
source: null
external_ref: sofa:review-finding:bd35f608e3599e233ba860b8bc7c7fce72a9f3a0b213c6e98b63366db1e12e4b
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
- type: duplicates
  target: sofa-pcuxytl6fn4kfsvo
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py:248-251 (find_followup 'except Exception: return None' feeding file_followup's create path)
scenario: The follow-up store read fails (transient b-tree error, lock contention, unreadable store) while a follow-up for the finding already exists. find_followup swallows the exception and returns None, indistinguishable from 'no match', so file_followup proceeds to create a second follow-up item for an already-filed finding.
expected: An unreadable store must not mint duplicates: the read failure should be distinguished from 'no match' - fail closed (propagate or return a sentinel that blocks filing), retry transient errors, or record the fail-open choice explicitly as intended behavior with the duplicate risk accepted.
observed: try: rows = self.store.list() / except Exception: return None (unchanged context lines in the diff; present on base). file_followup then creates a new item with external_ref=sofa:review-finding:<cause key> even though one may already be filed. This diff did not cause it and does not worsen it; the probe widening is orthogonal to the swallow path.
evidence: Diff context at promote.py:247-251 and the unchanged create path (guards[0].evidence: 'file_followup only has external_ref=ref in create'). Static reasoning only - no executed failure reproduction; the real store's failure modes were not in the supplied inputs.
suggested fix: File as its own work item, outside this pull request: make the dedup probe fail closed on store read failure (propagate, sentinel, or retry), or document the deliberate fail-open with the accepted duplicate risk. Never hold this change on it.
