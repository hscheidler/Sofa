---
schema: 1
id: sofa-a5f90d89421dedaa0e7888c8c7d7dfe2
title: 'Acceptance: C2'
type: chore
created: '2026-12-14T03:42:49Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-a5f90d89421dedaa0e7888c8c7d7dfe2
links: []
attachments: []
---

{"artifact":"src/sofa/project_planner.py:62","check":"python - <<'EOF' compare digest(encode([template, op, versions]).encode()) before and after on same inputs, or assert bindings(...).stamp equals pre-change digest EOF","expected":"stamp byte-identical to pre-change digest expression; SOFA_CONFIG_PIN check at project_planner.py:404 and implement.py:1493 still passes","id":"C2","kind":"executable"}
