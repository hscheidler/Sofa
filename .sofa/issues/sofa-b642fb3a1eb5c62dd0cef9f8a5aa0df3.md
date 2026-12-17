---
schema: 1
id: sofa-b642fb3a1eb5c62dd0cef9f8a5aa0df3
title: 'Acceptance: C4-happy-path'
type: chore
created: '2026-12-17T01:03:38Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-b642fb3a1eb5c62dd0cef9f8a5aa0df3
links: []
attachments: []
---

{"artifact":"tests/sofa/test_forge_token_open_once.py","check":"PYTHONPATH=src python -m unittest tests.sofa.test_forge_token_open_once.ForgeTokenOpenOnceTests.test_env_token_wins_and_private_file_is_stripped","expected":"SOFA_FORGE_TOKEN wins over file; valid 0600 file returns stripped token; no file configured -> None","id":"C4-happy-path","kind":"executable"}
