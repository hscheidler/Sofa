---
schema: 1
id: sofa-nculezjllgjtsh2l
title: 'File as its own work item, not part of this PR: narrow the except in…'
type: chore
created: '2026-12-14T01:09:37Z'
author: sofa
source: null
external_ref: sofa:review-finding:d854982f3bc86018ca18bf13cff811e368951fecc548d3c2a518c31c7a328760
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
location: src/sofa/promote.py find_followup, try/except Exception -> return None (head ~253-257; present unchanged in base f09bf8b5, visible as context in the supplied diff)
scenario: During a re-review, file_followup probes the store while store.list() raises (unreadable or transiently failing store backend); the finding is actually already filed in that store.
expected: A store-read failure must be distinguishable from 'not found': the probe must not report nothing-filed on a failed read, so the caller cannot create a duplicate item for a finding that exists.
observed: Any exception from store.list() is swallowed and find_followup returns None; file_followup treats that as not-filed and creates a second item under the same signature — the exact duplicate the probe guard exists to prevent.
evidence: Broad except present in supplied head source and untouched by this change (diff hunk context shows the identical try/except at base f09bf8b5). Established by static reading of the diff, not executed.
suggested fix: File as its own work item, not part of this PR: narrow the except in find_followup to the specific store-unavailable error class (or return a distinct cannot-read outcome) so a failed read is never treated as not-found; pin with a test that a failing store read cannot lead to a create.
