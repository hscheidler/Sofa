---
schema: 1
id: sofa-ca9faeaffa6883a5a22c7e15fe97d020
title: 'Acceptance: c2'
type: chore
created: '2026-12-16T19:23:20Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-ca9faeaffa6883a5a22c7e15fe97d020
links: []
attachments: []
---

{"artifact":"tests/","check":"python -m ruff check . and PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"ruff exit 0; no new failures.","id":"c2","kind":"executable"}
