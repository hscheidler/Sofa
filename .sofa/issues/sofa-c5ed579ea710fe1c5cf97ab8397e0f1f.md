---
schema: 1
id: sofa-c5ed579ea710fe1c5cf97ab8397e0f1f
title: 'Acceptance: C6-no-duplicate-restatement'
type: chore
created: '2026-12-15T21:39:30Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-c5ed579ea710fe1c5cf97ab8397e0f1f
links: []
attachments: []
---

{"artifact":"docs/design/dashboard-design.md","check":"python - <<'PY'\nimport pathlib\nt=pathlib.Path('docs/design/dashboard-design.md').read_text()\nl=[x for x in t.splitlines() if 'tripwire' in x.lower() or 'sensor' in x.lower()]\nassert sum(1 for x in l if 'canonical dotted' in x)<=1\nprint('ok')\nPY","expected":"exit 0: scope stated once; no duplicate restatement (doc rule: each element stated once)","id":"C6-no-duplicate-restatement","kind":"checklist"}
