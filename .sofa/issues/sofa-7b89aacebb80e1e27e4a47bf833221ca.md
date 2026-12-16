---
schema: 1
id: sofa-7b89aacebb80e1e27e4a47bf833221ca
title: 'Acceptance: c2'
type: chore
created: '2026-12-15T21:33:13Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7b89aacebb80e1e27e4a47bf833221ca
links: []
attachments: []
---

{"artifact":"tests/sofa/test_process_guidance_guards.py","check":"python -m unittest tests.sofa.test_process_guidance_guards.ProcessGuidanceTests.test_define_done_contract_states_pass_condition","expected":"exit 0 before change: red -> green after src/sofa/planning.py:58 CONTRACTS['define-done'] carries the pass-condition/no-count clause","id":"c2","kind":"executable"}
