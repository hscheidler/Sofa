---
schema: 1
id: sofa-a6defba3751fc87a05dadc63d0a2db62
title: Route all three diff builds through render_diff
type: task
created: '2026-12-14T11:57:06Z'
author: sofa
source: null
external_ref: sofa:task:sofa-a6defba3751fc87a05dadc63d0a2db62
links:
- type: parent-child
  target: sofa-uh6rkjyzgdpjawaa
- type: blocks
  target: sofa-ecb934ee744538b4f42898fe43e6902b
- type: blocks
  target: sofa-vjmbvy367nlwwbj2
- type: blocks
  target: sofa-kpg3265r43tqxdsb
- type: blocks
  target: sofa-kergigdmkhsqzppg
- type: blocks
  target: sofa-g7d6t4aygkgevp6q
- type: blocks
  target: sofa-zyhdd6rujbqzibur
- type: blocks
  target: sofa-h2dm662cs5tk2ae5
attachments: []
---

Replace bare builds with render_diff: Worker.context implement.py:888, Delivery._advance delivery.py:521, Promote.review promote.py:116. Same context["diff"] string key, same base/head, add diff_context=12 key only if needed. Keep sources/base_sources/files_at untouched. Add C4 assertions (inspect.getsource) to tests/sofa/test_diff_render.py. No bare git diff base head remains at those sites.
