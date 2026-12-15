---
schema: 1
id: sofa-4eptohshrabrvsvd
title: 'Own work item, never part of this pull request: parse state defensively in…'
type: chore
created: '2026-12-13T22:28:02Z'
author: sofa
source: null
external_ref: sofa:review-finding:c558d28fc4ceb77b7b0c0e0ed182302805ea7805963ec4bd17e00dcf633d932f
links:
- type: discovered-from
  target: sofa-bac9a95c6f6e04f8025096f5949d4622
- type: duplicates
  target: sofa-bd2tlm5okf3al2sp
attachments: []
---

Independently found by the review of sofa-bac9a95c6f6e04f8025096f5949d4622 (pull request #103) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py reconcile() master loop, the line state = json.loads(self._state_path(iid).read_text(encoding="utf-8")) — carried into this diff as unchanged context
scenario: A state file that belongs to an existing master contains invalid JSON or a non-object (foreign edit or truncated file).
expected: reconcile() reports the unreadable state as drift and continues scanning the remaining records.
observed: The parse error propagates and reconcile() returns nothing; behavior is identical at base 9aa84a4 — the call is carried unchanged into the rewritten loop, so this change neither caused nor newly exposed it.
evidence: Diff hunk shows the json.loads line as context between the removed 'state id mismatch' append and its replacement; base source at 9aa84a4 contains the same unguarded call with the same crash.
suggested fix: Own work item, never part of this pull request: parse state defensively in reconcile()'s master loop (report an unreadable state as a problem string and continue), with a failure-path test.
