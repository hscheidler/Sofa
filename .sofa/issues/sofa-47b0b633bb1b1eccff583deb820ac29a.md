---
schema: 1
id: sofa-47b0b633bb1b1eccff583deb820ac29a
title: 'Acceptance: dc-1'
type: chore
created: '2026-12-16T19:22:17Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-47b0b633bb1b1eccff583deb820ac29a
links: []
attachments: []
---

{"artifact":"src/sofa/profile.py (new helper beside profile_name:392)","check":"PYTHONPATH=src python -m unittest tests.sofa.test_profile_declared -v","expected":"all ProfileNameDeclaredTest + BindingsDeclaredResolvedTest pass; profile_name still returns profile key, planner fallback, raises ValueError naming profile on {} and {'profile': ''}","id":"dc-1","kind":"executable"}
