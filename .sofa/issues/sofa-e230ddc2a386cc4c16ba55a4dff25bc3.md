---
schema: 1
id: sofa-e230ddc2a386cc4c16ba55a4dff25bc3
title: 'Acceptance: C8'
type: chore
created: '2026-12-12T07:15:54Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-e230ddc2a386cc4c16ba55a4dff25bc3
links: []
attachments: []
---

{"artifact":"tests/sofa/test_dashboard.py","check":"python3 -m unittest tests.sofa.test_dashboard.DashboardTests.test_html_escapes_untrusted_text","expected":"issue title, park reason and error containing <script> appear escaped in / body","id":"C8","kind":"executable"}
