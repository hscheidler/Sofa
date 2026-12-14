---
schema: 1
id: sofa-8ce1abcdf20952e6250db01008bdba6a
title: 'Acceptance: C3'
type: chore
created: '2026-12-13T14:29:56Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-8ce1abcdf20952e6250db01008bdba6a
links: []
attachments: []
---

{"artifact":"tests/sofa/test_implement.py (new MutationOccursTests) against src/sofa/implement.py mutation_occurs","check":"Cases test_mutation_occurs_true_at_head, _false_when_absent, _false_for_symlink, _false_for_missing_file over a tempfile tree.","expected":"True only when exact old substring present; all other inputs False; symlink not followed (matches implement.py:753-769).","id":"C3","kind":"executable"}
