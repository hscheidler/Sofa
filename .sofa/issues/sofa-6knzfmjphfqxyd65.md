---
schema: 1
id: sofa-6knzfmjphfqxyd65
title: 'File as its own hardening work item on src/sofa/decisions.py: extend the…'
type: chore
created: '2026-12-16T15:04:44Z'
author: sofa
source: null
external_ref: sofa:review-finding:2a020f6ae30104615b6d1e47ee68163e9d308ed79061998b0dbdcca24efe2ef6
links:
- type: discovered-from
  target: sofa-ca3aeca83227b1655c6df5fdc20da9ae
- type: duplicates
  target: sofa-n2n7pcohz24dxenf
attachments: []
---

Independently found by the review of sofa-ca3aeca83227b1655c6df5fdc20da9ae (pull request #275) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/sofa/decisions.py tick loop at head 604a636c (hunk after line 223): guard 'if not isinstance(d, dict): ... continue' followed by 'elif d.get("state") != "waiting": results.append(decide(store, item["id"], d["id"], ...))' and 'elif now >= datetime.fromisoformat(d["deadline"]):'
scenario: A waiter carries the sofa:waiting label and its metadata.sofa.decision is a dict that is missing a key a branch reads directly — for example an empty dict {} left by a partial merge-style unwind — with the item open.
expected: Per the stated purpose of the introduced guard ('one damaged item skips its own repair instead of aborting every other waiter in this sweep'), the damaged record is contained and the remaining waiters in the sweep are still repaired.
observed: The isinstance check only excludes non-dict blocks. Any dict-shaped block passes it, and the replay branch evaluates d['id'] and the expiry branch d['deadline'] as direct subscripts, so tick raises KeyError and the whole sweep aborts, stranding the other waiters until the damaged metadata is fixed by hand. This is unchanged from base, whose removed lines read d['state'] and d['actor'] as direct subscripts and aborted identically; this change narrowed the damage family it contains but did not introduce or worsen the residual one.
evidence: Static read of the supplied implement diff (removed base lines 'd = item["metadata"]["sofa"]["decision"]; if d["state"] != "waiting":' versus the head guard and d['id']/d['deadline'] subscripts). Not executed: no own shell by design, and no damaged-metadata reproduction was run.
suggested fix: File as its own hardening work item on src/sofa/decisions.py: extend the introduced damaged-record guard beyond isinstance(d, dict) so that an open waiter whose decision block is a dict lacking the key the branch needs (d['id'] in the replay branch, d['deadline'] at the expiry parse) routes to the same skip-or-drop-label containment instead of a KeyError aborting the sweep; reproduce the abort on a fixture with metadata.sofa.decision == {} first. This item does not block the present pull request.
