---
schema: 1
id: sofa-yiipr3aci5tdtxmz
title: 'Wrap the parse: on ValueError treat the row as stale and record a one-line…'
type: chore
created: '2026-12-14T04:26:50Z'
author: sofa
source: null
external_ref: sofa:review-finding:8bf9b24da26b09166a48ba55754d25ca20e1b0bb211fee742c729a69c8471e9c
links:
- type: discovered-from
  target: sofa-590839329aba838d02504f2dbd4b497a
- type: duplicates
  target: sofa-i2vdj32sxgmb2fos
attachments: []
---

Independently found by the review of sofa-590839329aba838d02504f2dbd4b497a (pull request #121) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/planning.py:222-241 (step_context dedupe branch, datetime.fromisoformat(closed_at ...))
scenario: The tracker holds a closed row on the dedupe source path whose closed_at is a malformed timestamp; every dedupe step for items on that path raises ValueError while building the pool and the step fails until the data is repaired.
expected: An unparseable closed_at is skipped (treated as stale) or surfaces as a named diagnostic instead of crashing step_context.
observed: Base raised KeyError for a closed row without closed_at and ValueError for a malformed one; this change removes the KeyError case (r.get('closed_at') with 'not closed_at' treated as stale) but keeps the unguarded fromisoformat parse, so the malformed-string crash survives the rewrite unchanged.
evidence: Base and head hunks of the dedupe predicate in planning.py; the parse is reached only for r['status'] == 'closed' in both revisions.
suggested fix: Wrap the parse: on ValueError treat the row as stale and record a one-line diagnostic naming the row id and the raw timestamp.
