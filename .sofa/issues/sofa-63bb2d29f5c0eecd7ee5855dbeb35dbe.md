---
schema: 1
id: sofa-63bb2d29f5c0eecd7ee5855dbeb35dbe
title: 'Acceptance: C2'
type: chore
created: '2026-12-13T17:19:46Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-63bb2d29f5c0eecd7ee5855dbeb35dbe
links: []
attachments: []
---

{"artifact":"tests/sofa/test_profile.py","binding":"implementation task; end-state check","check":"same command; the new case uses self.assertRaisesRegex(ValueError, 'model server returned no data inventory') around model_inventory('http://127.0.0.1:8080/v1') with local_json patched to ({'data': 'oops'}, None)","expected":"exactly that ValueError; message match, not any ValueError","id":"C2","kind":"executable","source":"src/sofa/project_config.py:262-263; item decision sofa-7pg7gyz2z5i3jarg"}
