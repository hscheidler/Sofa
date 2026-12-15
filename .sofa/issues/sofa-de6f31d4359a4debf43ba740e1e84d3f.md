---
schema: 1
id: sofa-de6f31d4359a4debf43ba740e1e84d3f
title: 'Acceptance: D7'
type: chore
created: '2026-12-13T10:42:06Z'
author: sofa
source: null
external_ref: sofa:criterion:sofa-de6f31d4359a4debf43ba740e1e84d3f
links: []
attachments: []
---

{"artifact":"pyproject.toml, config/process/process.sofa.yaml","check":"python -m ruff check . && python -m mypy src/sofa src/ottoman src/diwan && PYTHONPATH=src python -m unittest discover -s tests -t . -p 'test_*.py'","expected":"All three exit 0, full unfiltered suite green, no new ruff/mypy/unittest diagnostic; src/sofa/delivery.py has no long-line or docstring regression","id":"D7","kind":"executable"}
