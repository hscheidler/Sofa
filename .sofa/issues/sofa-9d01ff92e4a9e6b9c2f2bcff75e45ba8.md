---
schema: 1
id: sofa-9d01ff92e4a9e6b9c2f2bcff75e45ba8
title: 'Acceptance: c2-fsync-failure-contract'
type: chore
created: '2026-12-15T19:05:48Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-9d01ff92e4a9e6b9c2f2bcff75e45ba8
links: []
attachments: []
---

{"artifact":"tests/sofa/test_project_config_durable_contract.py","check":"Run the same test with the temp-file os.fsync spy raising OSError.","expected":"write_json and write_jsonl raise OSError, emit no success activity event, leave the previous target content intact and remove the temp file.","id":"c2-fsync-failure-contract","kind":"executable"}
