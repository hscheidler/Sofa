---
schema: 1
id: sofa-ydtq6jpecmywfhcx
title: 'As its own work item: wrap the collection-loop read in try/except (OSError,…'
type: chore
created: '2026-12-15T16:56:05Z'
author: sofa
source: null
external_ref: sofa:review-finding:d11690a7abded16b758670e6feb40c78d51ea125a07110d249c78ea89216a16c
links:
- type: discovered-from
  target: sofa-ba2989c5f87297abe3e4eb7f7a483d6c
- type: duplicates
  target: sofa-3myw6zsxzpgq56zp
attachments: []
---

Independently found by the review of sofa-ba2989c5f87297abe3e4eb7f7a483d6c (pull request #235) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py:464-466 (master collection loop in reconcile: front, _ = _split_master(path.read_text(encoding="utf-8")))
scenario: An operator copies a hand-edited master into issues/ — exactly the foreign-writer scenario this store serves, per the test module's own 'as after a copy that carried the master alone' — whose bytes are not valid UTF-8; the next reconcile calls read_text on it.
expected: Consistent with the sweep's own stated standard for notes ('one damaged note must not cost the operator every other problem it can see'), the unreadable master is named as a problem string and the sweep continues to report every other health problem.
observed: path.read_text(encoding="utf-8") in the collection loop raises UnicodeDecodeError, which nothing in reconcile catches: the whole health sweep aborts with a traceback and hides every other problem. Base behaved identically (the read was inline in the single loop), so this change neither introduced nor newly exposed it — on abort head leaves the tree fully untouched where base left partial side effects, which is no worse.
evidence: Diff hunk of the collection loop shows the unguarded read; no try/except wraps it or reconcile; the 1008-case head suite is green, so no check exercises an undecodable master and none contradicts this; the same file's history-log handling demonstrates the continuation standard the codebase already applies to logs and notes.
suggested fix: As its own work item: wrap the collection-loop read in try/except (OSError, UnicodeDecodeError) and append an 'unreadable master: {path.name}' problem string, extending the sweep-continuity standard from notes and history logs to masters.
