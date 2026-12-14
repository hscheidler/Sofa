---
schema: 1
id: sofa-b7bd81221bdbfcbde951ae8d68cdaf6f
title: Pass profiles to worker env; drop controller fallback
type: task
created: '2026-12-13T09:30:00Z'
author: sofa
source: null
external_ref: sofa:task:sofa-b7bd81221bdbfcbde951ae8d68cdaf6f
links:
- type: parent-child
  target: sofa-ga2ywqyollt3yz3r
- type: validates
  target: sofa-3edb71a9c7ea30eab311d92648521f09
- type: blocks
  target: sofa-a06fbdea76a6cdee86727382943c0775
- type: blocks
  target: sofa-pee47cijufocwn74
attachments: []
---

In Controller.advance child env add SOFA_DECLARED_PROFILE=spec.get('declared_profile','') and SOFA_RESOLVED_PROFILE=spec.get('resolved_profile','') beside SOFA_CONFIG_PIN (src/sofa/controller.py:748-755). Replace 'template.get(...) or "mvp"' at :127 with profile_name(template); keep the try/except returning (1,1). Must hold: tests/sofa/test_profile.py, test_runner.py:665-685, test_controller_concurrency.py green; chufu still gets mvp concurrency.
