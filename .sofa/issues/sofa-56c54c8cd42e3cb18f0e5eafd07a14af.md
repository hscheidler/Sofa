---
schema: 1
id: sofa-56c54c8cd42e3cb18f0e5eafd07a14af
title: 'Acceptance: B1'
type: chore
created: '2026-12-15T04:17:36Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-56c54c8cd42e3cb18f0e5eafd07a14af
links: []
attachments: []
---

{"artifact":"tests/sofa/test_checks.py::CheckTests.test_undeclared_excluded_module_fails_and_declared_one_passes","check":"Run the exclusion guard on an inventory holding a placeholder for a module absent from config/tests/excluded-modules.yaml, then for a module listed there with reason and owner.","expected":"Undeclared module fails naming the module; declared module passes; empty list means every discovery module must import.","id":"B1","kind":"executable"}
