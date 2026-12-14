---
schema: 1
id: sofa-82a81fb9de8c285c35d8fd1e651fcef3
title: 'Acceptance: C8'
type: chore
created: '2026-12-14T03:23:27Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-82a81fb9de8c285c35d8fd1e651fcef3
links: []
attachments: []
---

{"artifact":"git diff HEAD","check":"git diff --stat and git diff","expected":"Only tests/sofa/test_dashboard.py (metavar assertion + tail literal) and src/sofa/project.py (metavar tail) change. The head literal line `{init,import-chufu-todo,file,report,dashboard,` stays byte-identical. No add_parser, argument, dispatch or docstring change.","id":"C8","kind":"checklist"}
