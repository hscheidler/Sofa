---
schema: 1
id: sofa-ae1a0fb9bd7ec3dc93b9308cad74e349
title: Skip non-string external_ref rows in find_followup; repair totality sensor
type: task
created: '2026-12-16T09:34:57Z'
author: sofa
source: null
external_ref: sofa:task:sofa-ae1a0fb9bd7ec3dc93b9308cad74e349
links:
- type: parent-child
  target: sofa-ga2hnxe2pfxryzf7
attachments: []
---

src/sofa/promote.py:293-302 find_followup loop: read `er = r.get("external_ref")`; `continue` unless `isinstance(er, str)`; keep `er == ref` compare (and `in refs` membership where branch has it). Keep method signature `(self, ref)`, store.list try/except, return dict `{id,title}`. tests/sofa/test_promote_unhashable_external_ref.py: replace free-function import with `from sofa.promote import Promoter` and build via local store stub like tests/sofa/test_promote.py:48 `promoter()`; keep class `UnhashableExternalRefTests` and the three method names C2/C3/C4 name. Cases: list-ref row + string-ref match, `sofa-9` -> None; non-dict row, id-less row, dict-ref row, None-ref row skipped; file_followup over store.list with list-ref row returns match or created item. Invariants after: no TypeError on any row shape; None/missing refs never match; idempotency test behavior unchanged.
