---
schema: 1
id: sofa-e90ab8cd1d4c26efe0896bdeef947cb2
title: 'Acceptance: C5'
type: chore
created: '2026-12-16T04:07:59Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-e90ab8cd1d4c26efe0896bdeef947cb2
links: []
attachments: []
---

{"artifact":"src/sofa/planning.py","check":"grep -n 'bound_tree\\|holder.get' src/sofa/planning.py; grep -rn 'cite_or_refuse' src/sofa","expected":"Design claim: bound_tree(pin, ctx, tree) is a documented fallback in the checked_output docstring with explicit tree winning and gated steps failing closed. Not present at revision 19f8318a (0 hits); contract location unresolved, routed to Ask a Human.","id":"C5","kind":"checklist"}
