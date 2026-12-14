---
schema: 1
id: sofa-2de210c854b5807dc7b2c687cfcab1cf
title: Record master and state sha256 in _write
type: task
created: '2026-12-13T17:04:19Z'
author: sofa
source: null
external_ref: sofa:task:sofa-2de210c854b5807dc7b2c687cfcab1cf
links:
- type: parent-child
  target: sofa-arcoq7lqqwvtksp6
- type: validates
  target: sofa-96d6803e66ddc41448ced58cf6798b1e
- type: validates
  target: sofa-75b04f267a656479b82f811938aa3a59
attachments: []
---

In src/ottoman/store.py change _write (:129-135): serialize master once via _dump_master(front, body); compute master_sha256 = hashlib.sha256(master_text.encode()). Compute state['master_sha256'] before json.dumps; dump state text once; compute state_sha256 = sha256(state_text bytes); write that exact text with _atomic_write. Append master_sha256 and state_sha256 to the history line (existing fields at/rev/event). Keep write order master-then-state and history best-effort semantics unchanged. Add tests in tests/ottoman/test_store.py: test_writes_record_content_hashes reads state JSON and newest history line, compares against sha256 of exact master/state file bytes. Invariant after change: every new record carries both hashes; get()/_record (:136-137) may expose extra top-level master_sha256 key; _read (:121-127) unchanged; legacy records untouched.
