---
schema: 1
id: sofa-7yxswncpy6ufu2ft
title: 'Enrich the search_issues tool: filter by path/label and control the closed
  window'
type: chore
created: '2026-12-13T09:49:53Z'
author: sofa
source: null
external_ref: null
links: []
attachments: []
---

# Enrich the search_issues tool: filter by path/label and control the closed window

Steps that need to enumerate prior work have only a coarse text search, so candidate coverage is judged, not
proven.

Retro evidence: "search_issues filter by location/path so execute_config items are enumerable in one query" ·
"Issue search supporting exact-phrase and label filters with closed-window control, so candidate coverage is
provable" · "Read-only export of open Operations items for this component with the checkout, so duplicate check
needs no search API."

Fix: `search_issues` accepts path/location and label filters and a closed-window control. Acceptance: a
dedupe/related-tasks step can enumerate the exact candidate set in one call.
