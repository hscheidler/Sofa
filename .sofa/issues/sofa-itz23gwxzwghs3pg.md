---
schema: 1
id: sofa-itz23gwxzwghs3pg
title: 'File as a separate item: wrap the master-loop state read/parse (and _adopt''s…'
type: chore
created: '2026-12-13T23:58:49Z'
author: sofa
source: null
external_ref: sofa:review-finding:d13201d38bfb4fe8c1a32809ce46834437e48ce8f417f4bb1858d9b46b6d16f1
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
location: src/ottoman/store.py — Tracker.reconcile master-loop else-branch `state = json.loads(self._state_path(iid).read_text(encoding="utf-8"))`, byte-identical at base 9aa84a45 and head; the same malformed matched-state input also reaches the new duplicate-branch _adopt re-parse and _park -> get() re-read
scenario: issues/ holds {id}.md with a matching {id}.state.json whose bytes are truncated/malformed JSON or a valid-JSON non-object (a foreign partial write — the drift class reconcile exists to triage); operator runs reconcile().
expected: Per the change's own docstring ('park the drift it cannot resolve') and the guard pattern the implementer applied to orphan states: the unparseable file is named in a problem string, left untouched, and the scan continues so the rest of the report and imports survive.
observed: The parse sits outside any try/except; JSONDecodeError (or AttributeError on a non-object in _adopt's `state.get('rev')`) aborts reconcile — no problem list is returned, parks applied earlier in the run persist, later files go unexamined. Base 9aa84a45 has the identical unguarded parse in the same branch, so this crash predates the change; this change guarded only the new orphan surface. NEW SIGNATURE, not in the previous round's set — reported as divergence of the follow-up kind: a pre-existing-unrelated work item that must not hold this pull request.
evidence: Base and head hunks compared line-for-line: the else-branch json.loads is unchanged pre/post; no test feeds a malformed matched state; the 621 suite and the four mutation proofs do not cover this input. Static trace of reconcile, _adopt and _park.
suggested fix: File as a separate item: wrap the master-loop state read/parse (and _adopt's re-parse, and _park's get() re-read of the same file) in the same try/except _park_state now uses; on failure append a problem naming the file and continue the scan.
