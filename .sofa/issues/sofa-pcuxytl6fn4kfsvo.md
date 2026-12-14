---
schema: 1
id: sofa-pcuxytl6fn4kfsvo
title: 'Separate work item: make find_followup fail closed on store.list() exceptions…'
type: chore
created: '2026-12-14T01:09:41Z'
author: sofa
source: null
external_ref: sofa:review-finding:9e47e511b1c82774918b0f7021099cdb79f9d1a686435aa70cef868425f595e0
links:
- type: discovered-from
  target: sofa-115d64400a5dd9e97c7e6251ea638b3c
attachments: []
---

Independently found by the review of sofa-115d64400a5dd9e97c7e6251ea638b3c (pull request #116) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/promote.py:254-257 (try/except around self.store.list() in find_followup; context lines unchanged between f09bf8b5 and 0c0bd58)
scenario: A re-review files a follow-up while the store is transiently unreadable for list() but writable for create(): find_followup swallows the exception and returns None, the already-filed signature is never seen, and file_followup proceeds to create a second item for the same finding.
expected: The dedup guard should not silently fail open: a store-read failure should surface or fail closed so 'create once' holds under store flakiness.
observed: except Exception: return None returns None on any store.list() failure and file_followup (src/sofa/promote.py:271-275) continues straight to create whenever find_followup returns None.
evidence: Diff context lines at src/sofa/promote.py:254-257 identical on base and head; file_followup create path at src/sofa/promote.py:271-286.
suggested fix: Separate work item: make find_followup fail closed on store.list() exceptions (or record and surface the read failure) instead of returning None; must not be folded into this change.
