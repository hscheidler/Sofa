---
schema: 1
id: sofa-66s4zyrdyuavd7x7
title: 'File as its own item. Deciding check first: read Tracker.history() and any…'
type: chore
created: '2026-12-13T12:15:24Z'
author: sofa
source: null
external_ref: sofa:review-finding:e303807bb2d8504fc7945230a5567e2125a57fb1695b3c09067743c1d0e9a4bc
links:
- type: discovered-from
  target: sofa-666403d64b43e6c993e2b6f5c66c2230
attachments: []
---

Independently found by the review of sofa-666403d64b43e6c993e2b6f5c66c2230 (pull request #91) and filed rather than fixed there.

severity: minor
attribution: pre-existing-unrelated
location: src/ottoman/store.py:155-158 (Tracker._write history append; construction unchanged from base c7e2e3e8)
scenario: ENOSPC (or a kill during flush) while appending a history line leaves a partial JSON line without its trailing newline; the next append concatenates onto it, producing a malformed line mid-file and losing the next event as a parseable record.
expected: A torn history tail is either impossible (single append-mode write of the encoded line) or tolerated/flagged: readers and reconcile recognize a malformed tail so repair is a named procedure instead of a silent corrupt file.
observed: The append is a buffered text-mode write of json.dumps(line) + '\n' through a block-buffered stream; a mid-flush failure can leave bytes ending mid-JSON. The base code performed the identical append (minus hash fields), so this change neither introduced nor worsened it. Reader behavior on a malformed tail is not in the supplied evidence and no test covers a torn tail (573/573 suite contains none).
evidence: Diff context: (self.history_dir / f"{iid}.jsonl").open("a", encoding="utf-8") with a single log.write; base hunk shows the same construction; test inventory has no torn-tail case.
suggested fix: File as its own item. Deciding check first: read Tracker.history() and any read/reconcile paths for malformed-tail handling; if tails are already tolerated, downgrade to trivial. Otherwise pick a tail policy: readers skip/flag a malformed final line and reconcile reports it, or append via one append-mode write() of the pre-encoded line.
