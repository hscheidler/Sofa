---
schema: 1
id: sofa-dc88ddc52d4a1513ce9ff316d7eabe60
title: 'Acceptance: c1'
type: chore
created: '2026-12-15T19:08:52Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-dc88ddc52d4a1513ce9ff316d7eabe60
links: []
attachments: []
---

{"artifact":"tests/sofa/test_citation_resolution.py","check":"with self.assertLogs('sofa.citations', level='WARNING'): resolve(tree,'f.py:1-3') with _read_text mocked to None","expected":"One WARNING record; record.getMessage() contains 'f.py', token 'f.py:1-3', reason 'read-failed'","id":"c1","kind":"executable"}
