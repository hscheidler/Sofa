---
schema: 1
id: sofa-7f6ca59477a8c3bbec3c83bba5f72e9f
title: 'Acceptance: C3-mode-refusal'
type: chore
created: '2026-12-17T01:03:38Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-7f6ca59477a8c3bbec3c83bba5f72e9f
links: []
attachments: []
---

{"artifact":"tests/sofa/test_forge_token_open_once.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_forge_token_open_once.ForgeTokenOpenOnceTests.test_world_readable_file_is_refused_with_the_existing_message","expected":"mode 0o644 file -> Refused, message 'must be a private regular file you own (mode 600)' unchanged","id":"C3-mode-refusal","kind":"executable"}
