---
schema: 1
id: sofa-9b06dca675d87f3647fbf4dd8da18ac0
title: Key review findings by attribution+path+cause with legacy fallback
type: task
created: '2026-12-13T14:51:44Z'
author: sofa
source: null
external_ref: sofa:task:sofa-9b06dca675d87f3647fbf4dd8da18ac0
links:
- type: parent-child
  target: sofa-qhltwxwbnkh5zwey
- type: validates
  target: sofa-0127b5e1f538bc5a5406d8476c5ea71d
- type: validates
  target: sofa-d72b1c89541b64d12bd9b114f570ebaf
- type: validates
  target: sofa-1fdf4d36734669f3f02a842e89008e45
- type: validates
  target: sofa-562a76e912ce61e96b8837201bae5acd
- type: blocks
  target: sofa-fa4rg2kjubmwqbpn
attachments: []
---

In src/sofa/delivery.py:44-47 add `cause` to adversarial-review finding records. In review_result (src/sofa/delivery.py:202-227) compute key = digest([attribution, normalized location, normalized cause]); fallback to digest([attribution,location,scenario]) when cause absent or 'none'. Normalize location: strip trailing :line / :range. Normalize cause: lowercase, collapse whitespace, strip punctuation. On key collision merge: keep status 'open' if any open wins; keep max severity per SEVERITY tuple. Keep signature=key in record. Add unittests in tests/sofa/test_delivery.py: C1 near-duplicate cause+different location range+scenario prose -> len(findings)==1; C3 no cause -> legacy digest; C4 open/addressed + minor/major -> one finding, major, open. C7 existing validation test stays green.
