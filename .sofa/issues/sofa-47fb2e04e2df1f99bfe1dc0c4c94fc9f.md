---
schema: 1
id: sofa-47fb2e04e2df1f99bfe1dc0c4c94fc9f
title: 'Acceptance: C5-missing-file'
type: chore
created: '2026-12-17T01:03:38Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-47fb2e04e2df1f99bfe1dc0c4c94fc9f
links: []
attachments: []
---

{"artifact":"tests/sofa/test_forge_token_open_once.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_forge_token_open_once.ForgeTokenOpenOnceTests.test_missing_file_raises_the_same_exception_as_before","expected":"missing configured path raises FileNotFoundError, same class as path.stat() today","id":"C5-missing-file","kind":"executable"}
