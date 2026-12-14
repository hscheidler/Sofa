---
schema: 1
id: sofa-1f72de4faec7de4324d9098fd8bb799f
title: 'Acceptance: C7'
type: chore
created: '2026-12-13T23:05:42Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-1f72de4faec7de4324d9098fd8bb799f
links: []
attachments: []
---

{"artifact":"pyproject.toml:12-27; config/process/process.sofa.yaml:319-329","check":"python -m ruff check . && python -m mypy sofa && python -m unittest discover -s tests -p 'test_*.py'","expected":"exit 0; no new ruff/mypy diagnostic; full unfiltered unit suite passes on candidate revision (`process.sofa.yaml:319-329`). Observe failure mode: target env lacks ruff/mypy (verified absent); fall back to full suite only and say so.","id":"C7","kind":"executable"}
