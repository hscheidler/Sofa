---
schema: 1
id: sofa-a379f64c1e8bc49b2f1e61c5c73eddce
title: Migrate implement.py bindings unpack to named fields
type: task
created: '2026-12-14T03:42:49Z'
author: sofa
source: null
external_ref: sofa:task:sofa-a379f64c1e8bc49b2f1e61c5c73eddce
links:
- type: parent-child
  target: sofa-omaer24plpef7iga
- type: validates
  target: sofa-472012cfbf67b0050ae828bb71530ec7
- type: validates
  target: sofa-0fce34fd05f0125543cd7751d10f2d6f
- type: validates
  target: sofa-d7820dc10d5d6ad856cfe34f40add0f2
- type: validates
  target: sofa-417fcf103688c1ab3fb0b12f06fc234e
- type: blocks
  target: sofa-23682e9072aa6f06296eadf66e4e717c
attachments: []
---

In src/sofa/implement.py replace positional unpack at :1492 with full named unpack `op, p, files, versions, stamp = bindings(repo, cfg, template)`. Import line :1483 unchanged. Same file also passes values into Worker(...); do not change Worker signature or SOFA_CONFIG_PIN check at :1493. Invariant: no positional tuple unpack of bindings() remains in src/sofa; same-typed reorder cannot silently misbind.
