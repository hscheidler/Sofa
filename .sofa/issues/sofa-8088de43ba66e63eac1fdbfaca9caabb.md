---
schema: 1
id: sofa-8088de43ba66e63eac1fdbfaca9caabb
title: Use shared helper at project.py x3 and promote.py:289 with caller fallback
type: task
created: '2026-12-16T19:22:17Z'
author: sofa
source: null
external_ref: sofa:task:sofa-8088de43ba66e63eac1fdbfaca9caabb
links:
- type: parent-child
  target: sofa-ywhcmgzrs4kc6fju
- type: validates
  target: sofa-f13a47b57171e56eda85f420df2cf0fc
- type: blocks
  target: sofa-1032b0912605a994c699dbd7b7f0cdfd
attachments: []
---

Replace three inline declared-name expressions in src/sofa/project.py — file_issue:73, dashboard_context:154, report:289 — and one in src/sofa/promote.py:289 (file_followup) with declared_profile_name(template) or 'mvp' imported next to the existing local .profile load_profile import. Docstring at promote.py:275-289 and source-path computation unchanged. Invariant: file_issue source path, dashboard project lookup and file_followup source path identical for templates declaring profile or planner; keyless template still resolves mvp instead of raising.
