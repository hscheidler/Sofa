---
schema: 1
id: sofa-b9fcd6dffd22fe22e1f3c158ecaca64c
title: 'Acceptance: C4-pip-timeout-intact'
type: chore
created: '2026-12-15T11:24:49Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-b9fcd6dffd22fe22e1f3c158ecaca64c
links: []
attachments: []
---

{"artifact":"src/install/install.py:146-147","check":"grep -n 'check=True, timeout=1800' src/install/install.py","expected":"exit 0; pip repair call unchanged","id":"C4-pip-timeout-intact","kind":"checklist"}
