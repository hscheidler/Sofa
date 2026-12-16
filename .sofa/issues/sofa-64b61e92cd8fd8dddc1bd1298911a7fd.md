---
schema: 1
id: sofa-64b61e92cd8fd8dddc1bd1298911a7fd
title: 'Acceptance: C2-unhashable-row-skipped'
type: chore
created: '2026-12-16T09:34:57Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-64b61e92cd8fd8dddc1bd1298911a7fd
links: []
attachments: []
---

{"artifact":"tests/sofa/test_promote_unhashable_external_ref.py::UnhashableExternalRefTests::test_row_with_list_external_ref_is_skipped_and_match_found","check":"PYTHONPATH=src python -m unittest tests.sofa.test_promote_unhashable_external_ref.UnhashableExternalRefTests.test_row_with_list_external_ref_is_skipped_and_match_found","expected":"exit 0; rows [{'id':1,'external_ref':['foreign','record']},{'id':2,'external_ref':'sofa-2'}] -> {'id':2,'title':''}; ref 'sofa-9' -> None; no TypeError","id":"C2-unhashable-row-skipped","kind":"executable"}
