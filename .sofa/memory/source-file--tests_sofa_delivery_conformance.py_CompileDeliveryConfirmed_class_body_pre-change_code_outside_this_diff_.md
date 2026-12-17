---
schema: 1
key: source-file--tests_sofa_delivery_conformance.py_CompileDeliveryConfirmed_class_body_pre-change_code_outside_this_diff_
created: '2026-12-17T07:09:05Z'
expires: null
status: active
source:
- sofa-a916d679c10d06d81fcc86f940530c4c
links: []
supersedes: []
---

{"created": "2026-12-17T07:09:05Z", "evidence": "Implementer response keyed 4e4e5785... on this round's input; no head source for delivery_conformance.py beyond the diff hunks was supplied.", "expected": "Control flow that exists only to run cleanup carries the cleanup; a no-op finally is absent from tracked test code.", "id": "pre-existing-dead-finally-scaffolding", "location": "tests/sofa/delivery_conformance.py, CompileDeliveryConfirmed class body (pre-change code, outside this diff)", "observed": "The implementer response for 4e4e5785 states the identical pattern is present pre-change in CompileDeliveryConfirmed, was left untouched because it is not part of this diff, and was filed as a separate item; the class does not appear in the supplied diff or the unit inventory, so the presence is reported, not independently confirmed here.", "path": "tests/sofa/delivery_conformance.py, CompileDeliveryConfirmed class body (pre-change code, outside this diff)", "revision": "0777bf7f9ea4153f0be02ca813470878e5a61318", "scenario": "A maintainer editing or reading the pre-existing CompileDeliveryConfirmed conformance test reaches a try/finally whose sole finally statement is pass — the same dead scaffold this change removed from its own new classes — and must re-derive that no cleanup exists; a later editor may add assertions after the finally believing resources were released.", "severity": "trivial", "source": "sofa-a916d679c10d06d81fcc86f940530c4c"}
