---
schema: 1
id: sofa-8b526f0f96092d3cfcb5aea65bc5c7e8
title: 'Acceptance: C2'
type: chore
created: '2026-12-13T12:58:50Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-8b526f0f96092d3cfcb5aea65bc5c7e8
links: []
attachments: []
---

{"artifact":"tests/sofa/test_project_file.py::SingleWriteDigestTests::test_interrupted_create_keeps_matching_digest","check":"patch Store.issue to raise immediately after create returns; read persisted record from a fresh Store","expected":"persisted entry_sha256 == sha256(stored description); store history holds one 'created' event","id":"C2","kind":"executable"}
